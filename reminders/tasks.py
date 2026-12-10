from datetime import timedelta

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

@shared_task
def tick(queue_delivery=True):
    job, _ = JobRun.objects.get_or_create(job="health-reminders")
    now = timezone.now()
    try:
        for pk in Medicine.objects.filter(archived=False, paused=False).values_list("pk", flat=True).iterator():
            materialize(pk, now)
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


