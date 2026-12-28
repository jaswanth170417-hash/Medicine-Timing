import json
import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from django.db.models import F
from administration.models import JobRun
from django.template.loader import render_to_string
from pywebpush import WebPushException, webpush

from core.email_backend import BrevoEmailBackend, brevo_enabled
from notifications.messaging import (
    build_reminder_message,
    send_message,
    sms_enabled,
    whatsapp_enabled,
)
from notifications.models import Notification, Subscription

logger = logging.getLogger(__name__)
REMINDER_SUBJECTS = {
    "appointment": "Doctor appointment reminder",
    "followup": "Doctor follow-up reminder",
    "refill": "Medicine refill reminder",
}


def retry_ready(item, channel):
    attempts = list(item.message_logs.filter(
        channel=channel, is_automatic=True
    ).values_list("status", "created_at")[:3])
    if not attempts:
        return True
    if len(attempts) >= 3 or any(status != "failed" for status, _ in attempts):
        return False
    return attempts[0][1] <= timezone.now() - timedelta(minutes=2 ** len(attempts))


@transaction.atomic
def send(pk):
    item = (
        Notification.objects.select_related(
            "user__channels", "user__preferences", "user__verified", "user__profile"
        )
        .select_for_update(of=("self",))
        .filter(pk=pk, dismissed=False, user__is_active=True)
        .first()
    )
    if not item:
        return
    user = item.user
    prefs = getattr(user, "channels", None)
    privacy = getattr(user, "preferences", None)
    if not prefs:
        return
    body = "Open Medicine-Timing to view your reminder." if not privacy or privacy.private_alerts else item.body
    telugu = getattr(getattr(user, "profile", None), "language", "") == "te"
    if prefs.email and not item.email_sent:
        try:
            verified = getattr(user, "verified", None)
            details_allowed = verified and verified.email == user.email and privacy and not privacy.private_alerts
            email_body = body if details_allowed else "Open Medicine-Timing to view your reminder."
            subject = "Medicine-Timing reminder"
            connection = None
            if item.kind in REMINDER_SUBJECTS:
                if details_allowed:
                    subject = REMINDER_SUBJECTS[item.kind]
                    email_body = f"{subject}\n\n{body}\n\nOpen Medicine-Timing for details."
                if brevo_enabled():
                    connection = BrevoEmailBackend()
            if telugu:
                subject = "Medicine Timing గుర్తు చేసే సందేశం"
                email_body = "వివరాల కోసం Medicine Timing తెరవండి."
                if details_allowed:
                    email_body = build_reminder_message(user, item.kind, item.title, item.body)
            html = render_to_string("notifications/email.html", {
                "subject": subject, "body": email_body, "telugu": telugu,
            })
            item.email_sent = bool(send_mail(subject, email_body, None, [user.email], connection=connection, html_message=html))
        except Exception as error:
            logger.warning("Reminder email failed (%s)", type(error).__name__)
    if prefs.push and not item.push_sent and settings.VAPID_PRIVATE_KEY and settings.VAPID_SUBJECT:
        for sub in Subscription.objects.filter(user=user):
            try:
                webpush(
                    subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
                    data=json.dumps({"title": "Medicine-Timing", "body": body, "url": item.url, "tag": str(item.pk)}),
                    vapid_private_key=settings.VAPID_PRIVATE_KEY,
                    vapid_claims={"sub": settings.VAPID_SUBJECT},
                    ttl=1800,
                    timeout=10,
                )
                item.push_sent = True
            except WebPushException as error:
                if error.response is not None and error.response.status_code in (404, 410):
                    sub.delete()
                else:
                    logger.warning("Browser notification failed")
            except Exception as error:
                logger.warning("Browser notification failed (%s)", type(error).__name__)
    msg_text = build_reminder_message(user, item.kind, item.title, item.body)
    if prefs.sms and not item.sms_sent and sms_enabled() and retry_ready(item, "sms"):
        result = send_message(
            user, "sms", msg_text, kind=item.kind, notification=item, is_automatic=True
        )
        item.sms_sent = result.ok
    if prefs.whatsapp and not item.whatsapp_sent and whatsapp_enabled() and retry_ready(item, "whatsapp"):
        result = send_message(
            user, "whatsapp", msg_text, kind=item.kind, notification=item, is_automatic=True
        )
        item.whatsapp_sent = result.ok
    item.save(update_fields=["email_sent", "push_sent", "sms_sent", "whatsapp_sent"])


@shared_task
def dispatch():
    job, _ = JobRun.objects.get_or_create(job="notification-delivery")
    try:
        items = Notification.objects.filter(created_at__gte=timezone.now() - timedelta(minutes=45), dismissed=False)
        candidates = (
            items.filter(user__channels__email=True, email_sent=False)
            | items.filter(user__channels__push=True, push_sent=False)
            | items.filter(user__channels__sms=True, sms_sent=False)
            | items.filter(user__channels__whatsapp=True, whatsapp_sent=False)
        ).distinct()
        for pk in candidates.values_list("pk", flat=True).iterator():
            send(pk)
    except Exception as error:
        JobRun.objects.filter(pk=job.pk).update(failures=F("failures") + 1, last_error=type(error).__name__)
        raise
    JobRun.objects.filter(pk=job.pk).update(last_success=timezone.now(), last_error="")
