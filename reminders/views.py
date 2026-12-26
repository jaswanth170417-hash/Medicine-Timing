from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from reminders.models import Reminder
from reminders.services import ACTIVE, reconcile_user_reminders, respond

class ResponseForm(forms.Form):
    action = forms.ChoiceField(choices=[("taken","Taken"),("skipped","Skipped"),("snooze","Snooze")])
    units = forms.IntegerField(min_value=0,max_value=1000, required=False, label="Inventory units used")
    minutes = forms.TypedChoiceField(choices=[(5,"5 minutes"),(10,"10 minutes"),(30,"30 minutes"),(60,"1 hour")],
                                     coerce=int, required=False, label="Snooze duration")

@login_required
def listing(request):
    from datetime import timedelta
    now = timezone.now()
    reconcile_user_reminders(request.user, now)
    items = Reminder.objects.filter(medicine__user=request.user).select_related("medicine")
    from django.core.paginator import Paginator
    from core.periods import scheduled_between
    items = items.select_related("log").filter(medicine__name__icontains=request.GET.get("q", "")[:150])
    for key in ("start", "end"):
        if request.GET.get(key):
            try:
                day = forms.DateField().clean(request.GET[key])
                items = scheduled_between(items, day if key == "start" else None, day if key == "end" else None)
            except forms.ValidationError:
                messages.error(request,"Enter a valid date.")
                items = items.none()
    status = request.GET.get("status")
    if status in Reminder.Status.values:
        items = items.filter(status=status)
    return render(request, "reminders/list.html", {"items":Paginator(items.order_by("-scheduled","id"),50).get_page(request.GET.get("page")), "statuses":Reminder.Status.choices, "undo_since":now - timedelta(seconds=60),"now":now})

@login_required
def detail(request, pk):
    item = get_object_or_404(Reminder.objects.select_related("medicine"), medicine__user=request.user, pk=pk)
    form = ResponseForm(request.POST or None, initial={"units":item.medicine.units_per_dose,"minutes":10})
    can_respond = item.status in ACTIVE and item.scheduled <= timezone.now()
    if request.method == "POST" and request.POST.get("action") == "undo":
        from reminders.services import undo_taken
        receipt = forms.UUIDField(required=False)
        try:
            token = receipt.clean(request.POST.get("receipt"))
        except forms.ValidationError:
            token = None
        if token and undo_taken(request.user, pk, token):
            messages.success(request, "Taken undone.")
        else:
            messages.error(request, "Undo expired or stock changed.")
        return redirect("dashboard")
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        success = respond(request.user, pk, data["action"], data["units"], data["minutes"] or 10)
        if success:
            if data["action"] == "taken":
                messages.success(request, "Taken recorded." if item.log.deducted else
                                 "Taken recorded. Stock unchanged. Check stock and units per dose.")
            else:
                messages.success(request, "Reminder updated.")
        else:
            messages.error(request, "This reminder can no longer be updated.")
        if request.POST.get("next") == "dashboard":
            return redirect("dashboard")
        if request.POST.get("next") == "list":
            return redirect("reminders")
        return redirect("reminder-detail", pk=pk)
    return render(request, "reminders/detail.html", {"item":item,"form":form,"can_respond":can_respond})
