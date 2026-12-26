from django.db import models

from core.models import Record

class Reminder(Record):
    class Status(models.TextChoices):
        UPCOMING = "upcoming", "Upcoming"
        PENDING = "pending", "Pending"
        TAKEN = "taken", "Taken"
        SKIPPED = "skipped", "Skipped"
        MISSED = "missed", "Missed"
        CANCELLED = "cancelled", "Cancelled"

    medicine = models.ForeignKey("medicines.Medicine", on_delete=models.CASCADE, related_name="reminders")
    standalone = models.BooleanField(default=False)
    scheduled = models.DateTimeField()
    due = models.DateTimeField()
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.UPCOMING)
    dosage = models.CharField(max_length=120)

    class Meta:
        db_table = "medicine_reminders"
        ordering = ["scheduled"]
        indexes = [models.Index(fields=["status","due"]),
                   models.Index(fields=["medicine","status","-scheduled"], name="reminder_history_idx")]
        constraints = [models.UniqueConstraint(fields=["medicine","scheduled"], name="unique_medicine_occurrence")]

class MedicationLog(Record):
    reminder = models.OneToOneField(Reminder, on_delete=models.CASCADE, related_name="log")
    status = models.CharField(max_length=10, choices=Reminder.Status.choices)
    deducted = models.PositiveIntegerField(default=0)
    user_reported = models.BooleanField(default=True)

    class Meta:
        db_table = "medication_logs"
