from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_time
from django.views.decorators.http import require_POST

from core.forms import PhotoField, store_photo
from core.storage import remove, serve
from inventory.models import Inventory
from medicines.models import Medicine, Schedule
from reminders.models import Reminder
from reminders.services import ACTIVE, low_stock, materialize

class MedicineForm(forms.ModelForm):
    upload = PhotoField(required=False, label="Medicine photograph")
    times = forms.CharField(label="Reminder times", help_text="Enter 24-hour times separated by commas, for example 08:00, 20:30.")
    recurrence = forms.ChoiceField(choices=Schedule._meta.get_field("recurrence").choices)
    weekdays = forms.TypedMultipleChoiceField(choices=list(enumerate(["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"])),
                                               coerce=int, required=False, widget=forms.CheckboxSelectMultiple)
    quantity = forms.IntegerField(min_value=0, max_value=1_000_000, initial=0, label="Initial quantity", required=False)
    threshold = forms.IntegerField(min_value=0, max_value=1_000_000, initial=0, label="Low-stock threshold")

    class Meta:
        model = Medicine
        fields = ["name","upload","category","dosage","frequency","food","start","end","times","recurrence","weekdays",
                  "quantity","threshold","doctor","instructions"]
        widgets = {name: forms.DateInput(attrs={"type":"date"}, format="%Y-%m-%d") for name in ("start","end")}

    def clean_times(self):
        values = [piece.strip() for piece in self.cleaned_data["times"].split(",")]
        try:
            times = [parse_time(value) for value in values]
        except ValueError:
            times = []
        if not times or len(times) > 24 or any(t is None or t.second or t.microsecond or t.tzinfo for t in times):
            raise forms.ValidationError("Enter up to 24 valid times in HH:MM format.")
        return sorted(set(times))

    def clean(self):
        data = super().clean()
        if data.get("start") and data.get("end") and data["end"] < data["start"]:
            self.add_error("end", "The end date must be on or after the start date.")
        if data.get("recurrence") == "weekly" and not data.get("weekdays"):
            self.add_error("weekdays", "Choose at least one weekday.")
        return data

@login_required
def listing(request):
    items = Medicine.objects.filter(user=request.user).select_related("inventory").order_by("archived","name")
    return render(request, "medicines/list.html", {"items": items})

@login_required
def detail(request, pk):
    item = get_object_or_404(Medicine, user=request.user, pk=pk)
    return render(request, "medicines/detail.html", {"item": item, "schedules": item.schedules.order_by("time")})

@login_required
@transaction.atomic
def edit(request, pk=None):
    item = get_object_or_404(Medicine.objects.select_for_update(), user=request.user, pk=pk) if pk else Medicine(user=request.user)
    schedules = list(item.schedules.order_by("time")) if pk else []
    first = schedules[0] if schedules else None
    stock = getattr(item, "inventory", None)
    initial = {"start":timezone.localdate(), "times":", ".join(s.time.strftime("%H:%M") for s in schedules),
               "recurrence":first.recurrence if first else "daily", "weekdays":first.weekdays if first else [],
               "threshold":stock.threshold if stock else 0}
    form = MedicineForm(request.POST or None, request.FILES or None, instance=item, initial=initial)
    if pk:
        del form.fields["quantity"]
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        previous = item.photo
        if data["upload"]:
            item.photo = store_photo("medicine-photographs", request.user, data["upload"])
            transaction.on_commit(lambda: remove("medicine-photographs", previous), robust=True)
        form.save()
        zone = timezone.get_current_timezone_name()
        item.schedules.exclude(time__in=data["times"]).delete()
        for clock in data["times"]:
            item.schedules.update_or_create(time=clock, defaults={"recurrence":data["recurrence"],
                                                   "weekdays":data["weekdays"], "zone":zone})
        quantity = data.get("quantity") or 0
        stock, _ = Inventory.objects.select_for_update().get_or_create(
            medicine=item, defaults={"initial":quantity,"remaining":quantity,"threshold":data["threshold"]})
        stock.threshold = data["threshold"]
        stock.save(update_fields=["threshold"])
        low_stock(stock, f"stock-settings:{stock.pk}:{stock.remaining}:{stock.threshold}")
        materialize(item.pk, timezone.now(), refresh=True)
        messages.success(request, "Medicine saved.")
        return redirect("medicine-detail", pk=item.pk)
    return render(request, "components/form.html", {"form": form, "title": "Edit medicine" if pk else "Add medicine"})

@login_required
@require_POST
@transaction.atomic
def change(request, pk):
    item = get_object_or_404(Medicine.objects.select_for_update(), user=request.user, pk=pk)
    action = request.POST.get("action")
    if action == "delete":
        remove("medicine-photographs", item.photo)
        item.delete()
        return redirect("medicines")
    if action == "archive":
        item.archived = True
    elif action == "restore":
        item.archived = False
    elif action in {"pause","resume"}:
        item.paused = action == "pause"
    else:
        raise Http404
    item.save(update_fields=["paused","archived","updated_at"])
    if item.paused or item.archived:
        Reminder.objects.filter(medicine=item, status__in=ACTIVE).update(status="cancelled")
    else:
        materialize(item.pk, timezone.now(), refresh=True)
    return redirect("medicine-detail", pk=pk)

@login_required
def photo(request, pk):
    item = get_object_or_404(Medicine, user=request.user, pk=pk)
    if not item.photo:
        raise Http404
    return serve("medicine-photographs", item.photo)
