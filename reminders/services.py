from datetime import datetime, timedelta, timezone as utc
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils import timezone

from inventory.models import Inventory, Refill
from medicines.models import Medicine
from notifications.services import notify
from reminders.models import MedicationLog, Reminder

ACTIVE = [Reminder.Status.UPCOMING, Reminder.Status.PENDING]

def occurs(medicine, schedule, day):
    if day < medicine.start or (medicine.end and day > medicine.end):
        return False
    if schedule.recurrence == "custom":
        return (day - medicine.start).days % schedule.interval_days == 0
    return (schedule.recurrence == "daily"
            or (schedule.recurrence == "weekly" and day.weekday() in schedule.weekdays)
            or (schedule.recurrence == "once" and day == medicine.start))

@transaction.atomic
def materialize(medicine_id, now, refresh=False):
    medicine = Medicine.objects.select_for_update().filter(pk=medicine_id).first()
    if not medicine:
        return
    if refresh:
        medicine.reminders.filter(standalone=False, status__in=ACTIVE, scheduled__gte=now).update(status=Reminder.Status.CANCELLED)
    if medicine.paused or medicine.archived:
        return
    if refresh:
        singles = medicine.reminders.filter(standalone=True,status__in=ACTIVE,scheduled__gte=now)
        singles.filter(scheduled__date__lt=medicine.start).update(status="cancelled")
        if medicine.end:
            singles.filter(scheduled__date__gt=medicine.end).update(status="cancelled")
        singles.update(dosage=medicine.dosage)
    for schedule in medicine.schedules.filter(enabled=True):
        zone = ZoneInfo(schedule.zone)
        today = now.astimezone(zone).date()
        first_day = max(medicine.start, (schedule.created_at or now).astimezone(zone).date(), today - timedelta(days=7))
        last_day = today + timedelta(days=35)
        for offset in range((last_day - first_day).days + 1):
            day = first_day + timedelta(days=offset)
            if not occurs(medicine, schedule, day):
                continue
            at = datetime.combine(day, schedule.time, zone).astimezone(utc.utc)
            if at < (schedule.created_at or now) and not (refresh and at >= now):
                continue
            event, made = Reminder.objects.get_or_create(
                medicine=medicine, scheduled=at, defaults={"due": at, "dosage": medicine.dosage})
            if not made and event.status == Reminder.Status.CANCELLED and at >= now:
                Reminder.objects.filter(pk=event.pk).update(status=Reminder.Status.UPCOMING, due=at, dosage=medicine.dosage)

def low_stock(inventory, key):
    if inventory.remaining <= inventory.threshold and not inventory.medicine.archived:
        medicine = inventory.medicine
        notify(medicine.user_id, key, "refill", "Medicine refill", f"{medicine.name} has {inventory.remaining} units remaining.",
               reverse("inventory"))

@transaction.atomic
def reconcile_reminder(pk, now):
    reminder = Reminder.objects.select_for_update().filter(pk=pk).first()
    if not reminder or reminder.status not in ACTIVE or reminder.due > now:
        return
    medicine = reminder.medicine
    url = reverse("reminder-detail", args=[pk])
    if reminder.due <= now - timedelta(minutes=settings.MISSED_AFTER_MINUTES):
        reminder.status = Reminder.Status.MISSED
        MedicationLog.objects.get_or_create(reminder=reminder, defaults={"status": reminder.status, "user_reported": False})
        notify(medicine.user_id, f"missed:{pk}", "missed", "Missed reminder", medicine.name, url)
    else:
        reminder.status = Reminder.Status.PENDING
        notify(medicine.user_id, f"dose:{pk}:{reminder.due.isoformat()}", "medicine", "Medicine reminder",
               f"{medicine.name} · {reminder.dosage}", url)
    reminder.save(update_fields=["status", "updated_at"])

@transaction.atomic
def respond(user, pk, action, units=1, minutes=10):
    from django.shortcuts import get_object_or_404

    reminder = get_object_or_404(Reminder.objects.select_for_update(), pk=pk, medicine__user=user)
    now = timezone.now()
    if reminder.status not in ACTIVE or reminder.scheduled > now:
        return False
    if reminder.due <= now - timedelta(minutes=settings.MISSED_AFTER_MINUTES):
        reconcile_reminder(pk, now)
        return False
    if action == "snooze":
        reminder.due = now + timedelta(minutes=minutes)
        reminder.status = Reminder.Status.UPCOMING
    else:
        reminder.status = action
        MedicationLog.objects.create(reminder=reminder, status=action)
        if action == Reminder.Status.TAKEN:
            inventory = Inventory.objects.select_for_update().filter(medicine=reminder.medicine).first()
            if inventory:
                consumed = min(units, inventory.remaining)
                inventory.remaining -= consumed
                inventory.save(update_fields=["remaining", "updated_at"])
                refill = Refill.objects.create(inventory=inventory, change=-consumed, balance=inventory.remaining, reason="taken")
                low_stock(inventory, f"refill:{refill.pk}")
    reminder.save()
    return True

