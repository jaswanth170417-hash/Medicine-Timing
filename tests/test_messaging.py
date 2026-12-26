import base64
import hashlib
import hmac
import json
from datetime import timedelta
from unittest.mock import Mock, patch

import requests
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Preferences, Profile, User
from appointments.models import Appointment, Doctor
from inventory.models import Inventory
from medicines.models import Medicine
from notifications.messaging import (
    PRIVACY_FALLBACK,
    build_reminder_message,
    normalize_phone,
    send_message,
)
from notifications.models import ChannelPreference, MessageLog, Notification
from notifications.tasks import dispatch


def _response(status=200, payload=None):
    resp = Mock()
    resp.status_code = status
    resp.json.return_value = payload or {}
    return resp


class PhoneNormalizationTests(TestCase):
    def test_indian_and_international_numbers(self):
        self.assertEqual(normalize_phone("9876543210"), "+919876543210")
        self.assertEqual(normalize_phone("098765 43210"), "+919876543210")
        self.assertEqual(normalize_phone("919876543210"), "+919876543210")
        self.assertEqual(normalize_phone("+91 98765-43210"), "+919876543210")
        self.assertEqual(normalize_phone("+1 (415) 555-2671"), "+14155552671")
        self.assertEqual(normalize_phone("0044 7700 900123"), "+447700900123")

    def test_invalid_numbers_rejected(self):
        for bad in ("", "abc", "+911234567890", "123"):
            with self.assertRaises(ValueError):
                normalize_phone(bad)


class MessagingIntegrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="member@example.org",
            email="member@example.org",
            password="StrongPassword!123",
        )
        Profile.objects.create(
            user=self.user,
            full_name="Test Member",
            mobile="+91 98765 43210",
            consent_at=timezone.now(),
        )
        Preferences.objects.create(user=self.user, private_alerts=False)
        self.channels = ChannelPreference.objects.create(
            user=self.user, sms=True, whatsapp=True, sms_consent_at=timezone.now(), whatsapp_consent_at=timezone.now()
        )
        self.med = Medicine.objects.create(
            user=self.user,
            name="Amlodipine",
            category="Tablet",
            dosage="5mg",
            frequency="Once daily",
            start=timezone.localdate(),
        )
        Inventory.objects.create(medicine=self.med, initial=10, remaining=2, threshold=3)
        self.doctor = Doctor.objects.create(user=self.user, name="Dr. Rao", clinic="City Clinic")
        self.appt = Appointment.objects.create(
            user=self.user,
            doctor=self.doctor,
            at=timezone.now() + timedelta(days=1),
            kind="followup",
            reason="BP Follow-up",
        )

    def test_consent_required_before_calling_provider(self):
        self.channels.sms = False
        self.channels.save(update_fields=["sms"])
        with override_settings(SMS_PROVIDER="fast2sms", FAST2SMS_API_KEY="k"):
            with patch("notifications.messaging.requests.post") as post:
                res = send_message(self.user, "sms", "Hello")
        self.assertFalse(res.ok)
        self.assertEqual(res.status, MessageLog.Status.SKIPPED)
        post.assert_not_called()
        self.assertEqual(MessageLog.objects.filter(user=self.user, status="skipped").count(), 1)

    @override_settings(SMS_PROVIDER="fast2sms", FAST2SMS_API_KEY="f2s-key", FAST2SMS_ROUTE="q")
    def test_fast2sms_india_success(self):
        with patch("notifications.messaging.requests.post", return_value=_response(200, {"return": True, "request_id": "req123"})) as post:
            res = send_message(self.user, "sms", "Take Amlodipine 5mg")
        self.assertTrue(res.ok)
        self.assertEqual(res.provider, "fast2sms")
        self.assertEqual(res.provider_message_id, "req123")
        args, kwargs = post.call_args
        self.assertEqual(kwargs["json"]["numbers"], "9876543210")

    @override_settings(SMS_PROVIDER="msg91", MSG91_AUTH_KEY="m91", MSG91_TEMPLATE_ID="tmpl1", MSG91_SENDER_ID="MEDTIM")
    def test_msg91_sms_success(self):
        with patch("notifications.messaging.requests.post", return_value=_response(200, {"type": "success", "request_id": "m91-1"})) as post:
            res = send_message(self.user, "sms", "Take Amlodipine")
        self.assertTrue(res.ok)
        self.assertEqual(post.call_args.kwargs["json"]["recipients"][0]["mobiles"], "919876543210")

    @override_settings(
        SMS_PROVIDER="twilio",
        WHATSAPP_PROVIDER="twilio",
        TWILIO_ACCOUNT_SID="AC123",
        TWILIO_AUTH_TOKEN="tok123",
        TWILIO_SMS_FROM="+15017122661",
        TWILIO_WHATSAPP_FROM="whatsapp:+14155238886",
    )
    def test_twilio_sms_and_whatsapp(self):
        with patch("notifications.messaging.requests.post", return_value=_response(201, {"sid": "SM001"})) as post:
            sms = send_message(self.user, "sms", "Test SMS")
            wa = send_message(self.user, "whatsapp", "Test WA")
        self.assertTrue(sms.ok and wa.ok)
        self.assertEqual(post.call_args_list[0].kwargs["data"]["To"], "+919876543210")
        self.assertEqual(post.call_args_list[1].kwargs["data"]["To"], "whatsapp:+919876543210")

    @override_settings(
        WHATSAPP_PROVIDER="meta",
        META_WA_TOKEN="meta-tok",
        META_WA_PHONE_NUMBER_ID="123456",
        META_WA_TEMPLATE_NAME="",
    )
    def test_meta_whatsapp_text_and_network_failure(self):
        with patch("notifications.messaging.requests.post", return_value=_response(200, {"messages": [{"id": "wamid.1"}]})):
            ok_res = send_message(self.user, "whatsapp", "Time for Amlodipine")
        self.assertTrue(ok_res.ok)
        self.assertEqual(ok_res.provider_message_id, "wamid.1")

        with patch("notifications.messaging.requests.post", side_effect=requests.Timeout("slow")):
            fail_res = send_message(self.user, "whatsapp", "Retry message")
        self.assertFalse(fail_res.ok)
        self.assertEqual(fail_res.status, MessageLog.Status.FAILED)
        self.assertIn("Could not reach Meta", fail_res.error)

    @override_settings(SMS_PROVIDER="fast2sms", FAST2SMS_API_KEY="k", MESSAGING_RATE_LIMIT_MANUAL=2)
    def test_rate_limiting_blocks_spam(self):
        with patch("notifications.messaging.requests.post", return_value=_response(200, {"return": True, "request_id": "r"})):
            r1 = send_message(self.user, "sms", "One")
            r2 = send_message(self.user, "sms", "Two")
            r3 = send_message(self.user, "sms", "Three")
        self.assertTrue(r1.ok and r2.ok)
        self.assertEqual(r3.status, MessageLog.Status.SKIPPED)
        self.assertIn("rate limit", r3.error.lower())

    def test_privacy_hides_medical_details(self):
        self.user.preferences.private_alerts = True
        self.user.preferences.save(update_fields=["private_alerts"])
        text = build_reminder_message(self.user, "medicine", "Medicine reminder", "Amlodipine 5mg")
        self.assertEqual(text, PRIVACY_FALLBACK)

    @override_settings(
        SMS_PROVIDER="fast2sms",
        FAST2SMS_API_KEY="k",
        WHATSAPP_PROVIDER="meta",
        META_WA_TOKEN="tok",
        META_WA_PHONE_NUMBER_ID="123", META_WA_TEMPLATE_NAME="reminder",
    )
    def test_manual_view_and_automatic_dispatch(self):
        self.client.force_login(self.user)
        with patch("notifications.messaging.requests.post", return_value=_response(200, {"return": True, "request_id": "req-m"})):
            resp = self.client.post(
                reverse("send-message"),
                {"channel": "sms", "source": f"medicine:{self.med.pk}"},
                follow=True,
            )
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Amlodipine")

        note = Notification.objects.create(
            user=self.user,
            key="dose:auto:1",
            kind="medicine",
            title="Medicine reminder",
            body="Amlodipine · 5mg",
            url="/reminders/",
        )
        def fake_post(url, **kwargs):
            if "fast2sms" in url:
                return _response(200, {"return": True, "request_id": "auto-sms"})
            return _response(200, {"messages": [{"id": "wamid.auto"}]})

        with patch("notifications.messaging.requests.post", side_effect=fake_post):
            dispatch()
        note.refresh_from_db()
        self.assertTrue(note.sms_sent)
        self.assertTrue(note.whatsapp_sent)

    def test_automatic_retry_backoff_and_limit(self):
        from notifications.tasks import retry_ready
        from datetime import timedelta

        note = Notification.objects.create(user=self.user, key="retry", kind="medicine")
        self.assertTrue(retry_ready(note, "sms"))
        for attempt in range(3):
            log = MessageLog.objects.create(user=self.user, notification=note, channel="sms",
                is_automatic=True, status="failed")
            self.assertFalse(retry_ready(note, "sms"))
            MessageLog.objects.filter(pk=log.pk).update(created_at=timezone.now()-timedelta(minutes=10))
            self.assertEqual(retry_ready(note, "sms"), attempt < 2)
        self.assertTrue(retry_ready(note, "whatsapp"))

    @override_settings(TWILIO_AUTH_TOKEN="secret-token", META_WA_VERIFY_TOKEN="vt", META_WA_APP_SECRET="appsec")
    def test_delivery_webhooks_verify_signatures_and_update_status(self):
        log_tw = MessageLog.objects.create(
            user=self.user, channel="sms", provider="twilio", recipient="+919876543210",
            body="Hi", status="sent", provider_message_id="SM999",
        )
        url = "http://testserver" + reverse("twilio-webhook")
        params = {"MessageSid": "SM999", "MessageStatus": "delivered"}
        raw_sig_input = url + "".join(f"{k}{params[k]}" for k in sorted(params))
        sig = base64.b64encode(hmac.new(b"secret-token", raw_sig_input.encode(), hashlib.sha1).digest()).decode()
        self.assertEqual(self.client.post(reverse("twilio-webhook"), params).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("twilio-webhook"), params, HTTP_X_TWILIO_SIGNATURE=sig).status_code,
            204,
        )
        log_tw.refresh_from_db()
        self.assertEqual(log_tw.status, "delivered")

        log_meta = MessageLog.objects.create(
            user=self.user, channel="whatsapp", provider="meta", recipient="+919876543210",
            body="Hi", status="sent", provider_message_id="wamid.meta9",
        )
        get_resp = self.client.get(reverse("meta-webhook"), {"hub.mode": "subscribe", "hub.verify_token": "vt", "hub.challenge": "ok123"})
        self.assertEqual(get_resp.status_code, 200)
        self.assertEqual(get_resp.content, b"ok123")
        payload = json.dumps({"entry": [{"changes": [{"value": {"statuses": [{"id": "wamid.meta9", "status": "delivered"}]}}]}]}).encode()
        meta_sig = "sha256=" + hmac.new(b"appsec", payload, hashlib.sha256).hexdigest()
        self.assertEqual(
            self.client.post(reverse("meta-webhook"), payload, content_type="application/json", HTTP_X_HUB_SIGNATURE_256=meta_sig).status_code,
            200,
        )
        log_meta.refresh_from_db()
        self.assertEqual(log_meta.status, "delivered")
