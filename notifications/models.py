from django.conf import settings
from django.db import models

from core.models import Record

class Notification(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    key = models.CharField(max_length=220)
    kind = models.CharField(max_length=16)
    title = models.CharField(max_length=200)
    body = models.TextField()
    url = models.CharField(max_length=200)
    read = models.BooleanField(default=False)
    dismissed = models.BooleanField(default=False)
    email_sent = models.BooleanField(default=False)
    push_sent = models.BooleanField(default=False)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user","dismissed","-created_at"], name="notice_inbox_idx"),
            models.Index(fields=["created_at"], condition=models.Q(dismissed=False), name="notice_delivery_idx"),
        ]
        constraints = [models.UniqueConstraint(fields=["user","key"], name="unique_notification_key")]

class ChannelPreference(Record):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="channels")
    email = models.BooleanField(default=False)
    push = models.BooleanField(default=False)

    class Meta:
        db_table = "notification_preferences"

class Subscription(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    endpoint = models.URLField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)

    class Meta:
        db_table = "push_subscriptions"
