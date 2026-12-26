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
    sms_sent = models.BooleanField(default=False)
    whatsapp_sent = models.BooleanField(default=False)

    class Meta:
        db_table = "notifications"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "dismissed", "-created_at"], name="notice_inbox_idx"),
            models.Index(fields=["created_at"], condition=models.Q(dismissed=False), name="notice_delivery_idx"),
        ]
        constraints = [models.UniqueConstraint(fields=["user", "key"], name="unique_notification_key")]


class ChannelPreference(Record):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="channels")
    email = models.BooleanField(default=False)
    push = models.BooleanField(default=False)
    sms = models.BooleanField(default=False)
    whatsapp = models.BooleanField(default=False)
    sms_consent_at = models.DateTimeField(null=True, blank=True)
    whatsapp_consent_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "notification_preferences"


class Subscription(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    endpoint = models.URLField(max_length=600, unique=True)
    p256dh = models.CharField(max_length=200)
    auth = models.CharField(max_length=100)

    class Meta:
        db_table = "push_subscriptions"


class MessageLog(Record):
    class Channel(models.TextChoices):
        SMS = "sms", "SMS"
        WHATSAPP = "whatsapp", "WhatsApp"

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENT = "sent", "Sent"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"
        SKIPPED = "skipped", "Skipped"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="message_logs"
    )
    notification = models.ForeignKey(
        Notification, on_delete=models.SET_NULL, null=True, blank=True, related_name="message_logs"
    )
    channel = models.CharField(max_length=10, choices=Channel.choices)
    provider = models.CharField(max_length=20, blank=True)
    recipient = models.CharField(max_length=24)
    kind = models.CharField(max_length=24, default="manual")
    body = models.TextField()
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.QUEUED)
    provider_message_id = models.CharField(max_length=120, blank=True)
    error = models.CharField(max_length=240, blank=True)
    is_automatic = models.BooleanField(default=False)

    class Meta:
        db_table = "message_logs"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="msglog_user_created_idx"),
            models.Index(fields=["provider_message_id"], name="msglog_provider_id_idx"),
        ]

    @property
    def masked_recipient(self):
        if len(self.recipient) <= 4:
            return "••••"
        return f"{self.recipient[:3]}••••{self.recipient[-4:]}"
