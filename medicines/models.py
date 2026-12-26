from django.conf import settings
from django.db import models

from core.models import Record

class Medicine(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    name = models.CharField(max_length=160)
    photo = models.CharField(max_length=300, blank=True)
    category = models.CharField(max_length=80)
    units_per_dose = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Stock units to subtract when taken. Leave blank for no automatic deduction.")
    dosage = models.CharField(max_length=120)
    frequency = models.CharField(max_length=120)
    food = models.CharField(max_length=10, choices=[("before","Before food"),("after","After food"),("none","No instruction")], default="none")
    start = models.DateField()
    end = models.DateField(blank=True, null=True)
    doctor = models.CharField(max_length=160, blank=True)
    instructions = models.TextField(max_length=2000, blank=True)
    paused = models.BooleanField(default=False)
    archived = models.BooleanField(default=False)

    class Meta:
        db_table = "medicines"
        indexes = [models.Index(fields=["user","archived","paused"]),
                   models.Index(fields=["user","archived","name"], name="medicine_listing_idx")]

    def __str__(self):
        return self.name

class Schedule(Record):
    medicine = models.ForeignKey(Medicine, on_delete=models.CASCADE, related_name="schedules")
    time = models.TimeField()
    recurrence = models.CharField(max_length=6, choices=[("daily","Daily"),("weekly","Selected weekdays"),("once","One time"),("custom","Every N days")])
    weekdays = models.JSONField(default=list, blank=True)
    zone = models.CharField(max_length=64)
    interval_days = models.PositiveSmallIntegerField(default=1)
    enabled = models.BooleanField(default=True)

    class Meta:
        db_table = "medicine_schedules"
        constraints = [models.UniqueConstraint(fields=["medicine","time"], name="unique_medicine_time")]
