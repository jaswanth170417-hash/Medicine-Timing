from django.conf import settings
from django.db import models

from core.models import Record

class SupportTicket(Record):
    email = models.EmailField()
    subject = models.CharField(max_length=150)
    message = models.TextField(max_length=2000)
    resolved = models.BooleanField(default=False)

    class Meta:
        db_table = "support_tickets"

class AuditLog(Record):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=180)

    class Meta:
        db_table = "audit_logs"

class Announcement(Record):
    title = models.CharField(max_length=160)
    body = models.TextField(max_length=1500)
    published = models.BooleanField(default=False)

class JobRun(Record):
    job = models.CharField(max_length=60, unique=True)
    last_success = models.DateTimeField(null=True)
    failures = models.PositiveIntegerField(default=0)
    last_error = models.CharField(max_length=120, blank=True)
