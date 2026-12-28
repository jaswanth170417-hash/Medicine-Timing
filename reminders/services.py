from datetime import datetime, timedelta, timezone as utc
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import models, transaction
from django.urls import reverse
from django.utils import timezone

from inventory.models import Inventory, Refill
from medicines.models import Medicine
from notifications.services import notify
from notifications.models import Notification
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
    planned = set()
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
            planned.add(at)
    if not planned:
        return
    # The medicine row lock serializes schedule edits with the periodic worker.
    existing = dict(medicine.reminders.filter(
        scheduled__range=(min(planned), max(planned))
    ).order_by().values_list("scheduled", "status"))
    missing = planned.difference(existing)
    Reminder.objects.bulk_create([
        Reminder(medicine=medicine, scheduled=at, due=at, dosage=medicine.dosage)
        for at in sorted(missing)
    ], batch_size=100, ignore_conflicts=True)
    restore = [at for at in planned if at >= now and existing.get(at) == Reminder.Status.CANCELLED]
    for start in range(0, len(restore), 500):
        medicine.reminders.filter(scheduled__in=restore[start:start+500], status=Reminder.Status.CANCELLED).update(
            status=Reminder.Status.UPCOMING, due=models.F("scheduled"), dosage=medicine.dosage)


def dismiss_medicine_refill_alerts(medicine):
    inventory = getattr(medicine, "inventory", None)
    if inventory is None:
        return
    notices = Notification.objects.filter(user_id=medicine.user_id, kind="refill")
    notices.filter(key__startswith=f"stock-settings:{inventory.pk}:").update(dismissed=True)
    refill_keys = (f"refill:{pk}" for pk in inventory.history.values_list("pk", flat=True))
    from itertools import islice

    while batch := list(islice(refill_keys, 500)):
        notices.filter(key__in=batch).update(dismissed=True)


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


def reconcile_user_reminders(user, now=None):
    now = now or timezone.now()
    pks = list(
        Reminder.objects.filter(medicine__user=user, status__in=ACTIVE, due__lte=now).values_list("pk", flat=True)
    )
    for pk in pks:
        reconcile_reminder(pk, now)

@transaction.atomic
def respond(user, pk, action, units=None, minutes=10):
    from django.shortcuts import get_object_or_404

    reminder = get_object_or_404(Reminder.objects.select_for_update(), pk=pk, medicine__user=user)
    now = timezone.now()
    if reminder.status not in ACTIVE or reminder.scheduled > now:
        return False
    if reminder.due <= now - timedelta(minutes=settings.MISSED_AFTER_MINUTES):
        reconcile_reminder(pk, now)
        return False
    # Prevent a queued delivery for the old due time after an action.
    Notification.objects.filter(user=user, key__startswith=f"dose:{pk}:", dismissed=False).update(dismissed=True)
    if action == "snooze":
        reminder.due = now + timedelta(minutes=minutes)
        reminder.status = Reminder.Status.UPCOMING
    else:
        reminder.status = action
        log = MedicationLog.objects.create(reminder=reminder, status=action)
        if action == Reminder.Status.TAKEN:
            inventory = Inventory.objects.select_for_update().filter(medicine=reminder.medicine).first()
            if units is None:
                units = reminder.medicine.units_per_dose
            if inventory and units and units <= inventory.remaining:
                consumed = units
                log.deducted = consumed
                log.save(update_fields=["deducted"])
                inventory.remaining -= consumed
                inventory.save(update_fields=["remaining", "updated_at"])
                refill = Refill.objects.create(inventory=inventory, change=-consumed, balance=inventory.remaining, reason="taken")
                low_stock(inventory, f"refill:{refill.pk}")
    reminder.save()
    return True


@transaction.atomic
def undo_taken(user, pk, receipt):
    reminder = Reminder.objects.select_for_update().filter(
        pk=pk, medicine__user=user, status="taken",
        medicine__paused=False, medicine__archived=False).first()
    if not reminder:
        return False
    log = MedicationLog.objects.filter(
        pk=receipt, reminder=reminder, status="taken", user_reported=True,
        created_at__gte=timezone.now() - timedelta(seconds=60)).first()
    if not log:
        return False
    if log.deducted:
        stock = Inventory.objects.select_for_update().get(medicine=reminder.medicine)
        last = stock.history.first()
        if not last or last.reason != "taken" or last.created_at < log.created_at or last.change != -log.deducted or last.balance != stock.remaining:
            return False
        Notification.objects.filter(user=user, key=f"refill:{last.pk}").update(dismissed=True)
        stock.remaining += log.deducted
        stock.save(update_fields=["remaining", "updated_at"])
        Refill.objects.create(inventory=stock, change=log.deducted, balance=stock.remaining, reason="correction")
    log.delete()
    Notification.objects.filter(user=user, key=f"dose:{pk}:{reminder.due.isoformat()}").update(dismissed=False)
    reminder.status = "upcoming" if reminder.due > timezone.now() else "pending"
    reminder.save()
    return True

