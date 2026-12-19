from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import transaction
from django.urls import reverse

from appointments.models import Appointment, AppointmentReminder
from notifications.services import notify

ACTIVE = [Appointment.Status.SCHEDULED, Appointment.Status.RESCHEDULED]

def update_alerts(appointment, offsets, now):
    appointment.alerts.filter(delivered_at__isnull=True).update(cancelled=True)
    if appointment.status not in ACTIVE:
        return
    for minutes in sorted(set(offsets)):
        due = appointment.at - timedelta(minutes=minutes)
        if due >= now:
            alert, created = AppointmentReminder.objects.get_or_create(appointment=appointment, due=due,
                                                                  defaults={"minutes_before": minutes})
            if not created and alert.delivered_at is None:
                AppointmentReminder.objects.filter(pk=alert.pk).update(cancelled=False, minutes_before=minutes)

@transaction.atomic
def deliver(pk, now):
    appointment_id = AppointmentReminder.objects.filter(pk=pk).values_list("appointment_id", flat=True).first()
    appointment = Appointment.objects.select_for_update().filter(pk=appointment_id).first()
    if not appointment or appointment.status not in ACTIVE or appointment.at <= now:
        return
    alert = appointment.alerts.select_for_update().filter(pk=pk, cancelled=False, delivered_at__isnull=True, due__lte=now).first()
    if not alert:
        return
    kind = "followup" if appointment.kind == "followup" else "appointment"
    zone = ZoneInfo(getattr(getattr(appointment.user, "profile", None), "timezone", "Asia/Kolkata"))
    when = appointment.at.astimezone(zone).strftime("%d %b %Y at %I:%M %p %Z")
    notify(appointment.user_id, f"appointment:{alert.pk}", kind, "Doctor appointment reminder",
           f"{appointment.doctor.name} · {when}", reverse("appointment-detail", args=[appointment.pk]))
    alert.delivered_at = now
    alert.save(update_fields=["delivered_at", "updated_at"])
