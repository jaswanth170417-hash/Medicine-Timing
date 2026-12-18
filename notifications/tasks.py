import json
import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from pywebpush import WebPushException, webpush

from notifications.models import Notification, Subscription

logger = logging.getLogger(__name__)

@transaction.atomic
def send(pk):
    item = Notification.objects.select_related(
        "user__channels", "user__preferences", "user__verified"
    ).select_for_update(of=("self",)).filter(pk=pk, dismissed=False, user__is_active=True).first()
    if not item:
        return
    user = item.user
    prefs = getattr(user, "channels", None)
    privacy = getattr(user, "preferences", None)
    if not prefs:
        return
    body = "Open Medicine-Timing to view your reminder." if not privacy or privacy.private_alerts else item.body
    if prefs.email and not item.email_sent:
        try:
            verified = getattr(user, "verified", None)
            email_body = body if verified and verified.email == user.email else "Open Medicine-Timing to view your reminder."
            item.email_sent = bool(send_mail("Medicine-Timing reminder", email_body, None, [user.email]))
        except Exception as error:
            logger.warning("Reminder email failed (%s)", type(error).__name__)
    if prefs.push and not item.push_sent and settings.VAPID_PRIVATE_KEY and settings.VAPID_SUBJECT:
        for sub in Subscription.objects.filter(user=user):
            try:
                webpush(subscription_info={"endpoint":sub.endpoint,"keys":{"p256dh":sub.p256dh,"auth":sub.auth}},
                        data=json.dumps({"title":"Medicine-Timing","body":body,"url":item.url,"tag":str(item.pk)}),
                        vapid_private_key=settings.VAPID_PRIVATE_KEY, vapid_claims={"sub":settings.VAPID_SUBJECT},
                        ttl=1800, timeout=10)
                item.push_sent = True
            except WebPushException as error:
                if error.response is not None and error.response.status_code in (404,410):
                    sub.delete()
                else:
                    logger.warning("Browser notification failed")
            except Exception as error:
                logger.warning("Browser notification failed (%s)", type(error).__name__)
    item.save(update_fields=["email_sent","push_sent"])

@shared_task
def dispatch():
    items = Notification.objects.filter(created_at__gte=timezone.now()-timedelta(minutes=45), dismissed=False)
    candidates = (items.filter(user__channels__email=True, email_sent=False)
                  | items.filter(user__channels__push=True, push_sent=False))
    for pk in candidates.values_list("pk", flat=True).iterator():
        send(pk)
