from datetime import timedelta
from itertools import islice

from django.core.cache import cache
from django.db import transaction
from django.utils.crypto import salted_hmac

from celery import shared_task
from django.db.models import F
from django.utils import timezone

from administration.models import JobRun
from core.maintenance import announcements
from appointments.models import Appointment, AppointmentReminder
from appointments.services import ACTIVE as APPOINTMENT_ACTIVE, deliver
from medicines.models import Medicine
from notifications.tasks import dispatch
from reminders.models import Reminder
from reminders.services import ACTIVE, materialize, reconcile_reminder

def extend_schedules(now):
    """Memoize successful 35-day planning, never due checks or notification delivery."""
    rows = Medicine.objects.filter(archived=False, paused=False).order_by("pk").values_list(
        "user_id", "pk", "updated_at"
    ).iterator(chunk_size=250)
    while batch := list(islice(rows, 250)):
        keys = {
            "planned:" + salted_hmac("schedule-v1", f"{user}:{pk}:{updated.isoformat()}").hexdigest(): pk
            for user, pk, updated in batch
        }
        try:
            hits = cache.get_many(keys)
        except Exception:
            # A cache outage must never stop the reminder worker.
            hits = {}
        done = {}
        for key, pk in keys.items():
            if key not in hits:
                materialize(pk, now)
                done[key] = True
        if done:
            transaction.on_commit(lambda markers=done: cache.set_many(markers, timeout=300), robust=True)


@shared_task
def tick(queue_delivery=True):
    job, _ = JobRun.objects.get_or_create(job="health-reminders")
    now = timezone.now()
    try:
        extend_schedules(now)
        for pk in Reminder.objects.filter(due__lte=now, status__in=ACTIVE).values_list("pk", flat=True).iterator():
            reconcile_reminder(pk, now)
        for pk in AppointmentReminder.objects.filter(due__lte=now, appointment__at__gt=now,
                cancelled=False, delivered_at__isnull=True).values_list("pk", flat=True).iterator():
            deliver(pk, now)
        Appointment.objects.filter(at__lt=now - timedelta(hours=2), status__in=APPOINTMENT_ACTIVE).update(status="missed")
        announcements()
        if queue_delivery:
            dispatch.delay()
    except Exception as error:
        JobRun.objects.filter(pk=job.pk).update(failures=F("failures")+1, last_error=type(error).__name__)
        raise
    JobRun.objects.filter(pk=job.pk).update(last_success=now, last_error="")


