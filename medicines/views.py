from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_time
from django.views.decorators.http import require_POST

from core.forms import PhotoField, store_photo
from core.storage import remove, serve
from inventory.models import Inventory
from medicines.models import Medicine, Schedule
from reminders.models import Reminder
from reminders.services import dismiss_medicine_refill_alerts, ACTIVE, low_stock, materialize

class MedicinePhotoError(Exception):
    """A photo could not be stored before any medicine changes were saved."""


class MedicineForm(forms.ModelForm):
    medicine_types = ("Tablet", "Capsule", "Liquid", "Injection", "Drops", "Inhaler", "Cream")
    frequencies = ("Once daily", "Twice daily", "Three times daily", "Weekly")
    upload = PhotoField(required=False, label="Medicine photograph")
    times = forms.CharField(label="Reminder times", help_text="Enter 24-hour times separated by commas, for example 08:00, 20:30.")
    recurrence = forms.ChoiceField(choices=Schedule._meta.get_field("recurrence").choices)
    weekdays = forms.TypedMultipleChoiceField(choices=list(enumerate(["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"])),
                                               coerce=int, required=False, widget=forms.CheckboxSelectMultiple)
    interval_days = forms.IntegerField(required=False, min_value=1, max_value=365,
                                       label="Days between reminders (Every N days only)")
    units_per_dose = forms.IntegerField(required=False, min_value=1, max_value=1000, label="Stock units per dose", help_text="Leave blank to keep stock unchanged when marking Taken.")
    quantity = forms.IntegerField(min_value=0, max_value=1_000_000, initial=0, label="Initial quantity", required=False)
    threshold = forms.IntegerField(min_value=0, max_value=1_000_000, initial=0, label="Low-stock threshold")

    class Meta:
        model = Medicine
        fields = ["name","category","dosage","frequency","food","start","end","times","recurrence","weekdays","interval_days",
                  "upload","quantity","units_per_dose","threshold","doctor","instructions"]
        widgets = {name: forms.DateInput(attrs={"type":"date"}, format="%Y-%m-%d") for name in ("start","end")}

        labels = {"category": "Medicine type", "frequency": "Frequency as prescribed"}
        widgets.update(category=forms.TextInput(attrs={"list": "medicine-types"}),
                       frequency=forms.TextInput(attrs={"list": "medicine-frequencies"}))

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
        if data.get("recurrence") == "custom" and not data.get("interval_days"):
            self.add_error("interval_days", "Enter the number of days between reminders.")
        return data

@login_required
def listing(request):
    items = Medicine.objects.filter(user=request.user).select_related("inventory").order_by("archived","name")
    items = items.filter(name__icontains=request.GET.get("q", "")[:150])
    filters = {"active":{"paused":False,"archived":False},"paused":{"paused":True,"archived":False},"archived":{"archived":True}}
    items = items.filter(**filters.get(request.GET.get("state"),{}))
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
    initial = {"start":item.start if pk else timezone.localdate(), "times":", ".join(s.time.strftime("%H:%M") for s in schedules),
               "recurrence":first.recurrence if first else "daily", "weekdays":first.weekdays if first else [],
               "interval_days":first.interval_days if first else 1, "threshold":stock.threshold if stock else 0}
    form = MedicineForm(request.POST or None, request.FILES or None, instance=item, initial=initial)
    if stock is not None:
        del form.fields["quantity"]
    if request.method == "POST" and form.is_valid():
        try:
            save_medicine(request.user, form)
        except MedicinePhotoError as exc:
            form.add_error("upload", str(exc))
        else:
            messages.success(request, "Medicine saved. Check alarm status on your Android phone after sync.")
            return redirect("dashboard")
    return render(request, "components/form.html", {"form": form, "title": "Edit medicine" if pk else "Add medicine"})

@login_required
@require_POST
@transaction.atomic
def change(request, pk):
    item = get_object_or_404(Medicine.objects.select_for_update(), user=request.user, pk=pk)
    action = request.POST.get("action")
    if action == "delete":
        transaction.on_commit(lambda: remove("medicine-photographs", item.photo), robust=True)
        dismiss_medicine_refill_alerts(item)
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


def save_medicine(user, form):
    item = form.instance
    data = form.cleaned_data
    previous = item.photo
    if data["upload"]:
        try:
            item.photo = store_photo("medicine-photographs", user, data["upload"])
        except (OSError, RuntimeError, ValueError) as exc:
            raise MedicinePhotoError(
                "Photo upload failed. Remove the photo and save again, or try another image."
            ) from exc
        transaction.on_commit(lambda: remove("medicine-photographs", previous), robust=True)
    form.save()
    zone = timezone.get_current_timezone_name()
    item.schedules.exclude(time__in=data["times"]).delete()
    # The unique medicine/time pair preserves IDs, creation dates and enabled flags.
    Schedule.objects.bulk_create(
        [Schedule(medicine=item, time=clock, recurrence=data["recurrence"],
                  interval_days=data.get("interval_days") or 1,
                  weekdays=data["weekdays"], zone=zone)
         for clock in data["times"]],
        update_conflicts=True,
        unique_fields=["medicine", "time"],
        update_fields=["recurrence", "interval_days", "weekdays", "zone", "updated_at"],
    )
    quantity = data.get("quantity")
    stock = Inventory.objects.select_for_update().filter(medicine=item).first()
    if stock is None and quantity is not None:
        stock = Inventory.objects.create(
            medicine=item, initial=quantity, remaining=quantity, threshold=data["threshold"]
        )
    if stock is not None:
        if stock.threshold != data["threshold"]:
            stock.threshold = data["threshold"]
            stock.save(update_fields=["threshold"])
        low_stock(stock, f"stock-settings:{stock.pk}:{stock.remaining}:{stock.threshold}")
    materialize(item.pk, timezone.now(), refresh=True)
