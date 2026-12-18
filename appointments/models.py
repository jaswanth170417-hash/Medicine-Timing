from django.conf import settings
from django.db import models

from core.models import Record

class Doctor(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=160)
    specialization = models.CharField(max_length=120, blank=True)
    clinic = models.CharField(max_length=160, blank=True)
    address = models.TextField(blank=True)
    phone = models.CharField(max_length=40, blank=True)

    class Meta:
        db_table = "doctors"

class Appointment(Record):
    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        RESCHEDULED = "rescheduled", "Rescheduled"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"
        MISSED = "missed", "Missed"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    doctor = models.ForeignKey(Doctor, on_delete=models.CASCADE)
    at = models.DateTimeField()
    kind = models.CharField(max_length=12, choices=[
        ("general","General consultation"),("followup","Follow-up consultation"),("routine","Routine checkup"),
        ("diagnostic","Diagnostic appointment"),("online","Online consultation"),("other","Other"),
    ])
    reason = models.TextField(max_length=1000, blank=True)
    notes = models.TextField(max_length=2000, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SCHEDULED)
    reminder_offsets = models.JSONField(default=list, blank=True)

    class Meta:
        db_table = "doctor_appointments"
        indexes = [
            models.Index(fields=["user", "at"]),
            models.Index(fields=["status", "at"]),
            models.Index(fields=["user", "status", "at"], name="appt_user_status_at_idx"),
        ]

class AppointmentReminder(Record):
    appointment = models.ForeignKey(Appointment, on_delete=models.CASCADE, related_name="alerts")
    minutes_before = models.PositiveIntegerField()
    due = models.DateTimeField()
    delivered_at = models.DateTimeField(null=True, blank=True)
    cancelled = models.BooleanField(default=False)

    class Meta:
        db_table = "appointment_reminders"
        indexes = [models.Index(fields=["cancelled","delivered_at","due"])]
        constraints = [models.UniqueConstraint(fields=["appointment","due"], name="unique_appointment_due")]
