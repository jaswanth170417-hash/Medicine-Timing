import re
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.mail import EmailMessage
from django.test import TestCase, override_settings
from django.urls import reverse

from administration.models import AuditLog, EmailLog
from core.email_backend import ResendDeliveryError


@override_settings(
    EMAIL_BACKEND="core.email_backend.ResendEmailBackend",
    RESEND_API_KEY="test-only",
    RESEND_FROM_EMAIL="Medicine-Timing <test@example.test>",
)
class ResendEmailTests(TestCase):
    def setUp(self):
        cache.clear()

    @patch("core.email_backend.requests.post")
    def test_password_reset_uses_https_backend_and_link_changes_password(self, post):
        post.return_value = Mock(status_code=200, json=lambda: {"id": "accepted-test-email"})
        user = get_user_model().objects.create_user(
            username="reset-demo", email="member@example.test", password="Initial-pass-943!",
        )
        response = self.client.post(reverse("password_reset"), {"email": user.email.upper()}, secure=True)
        self.assertEqual(response.status_code, 302)
        log = EmailLog.objects.get(template_slug="password_reset")
        self.assertEqual(log.status, EmailLog.Status.SENT)
        self.assertEqual(log.recipient, user.email)
        self.assertIsNone(log.sent_by)
        post.assert_called_once()
        self.assertEqual(post.call_args.args[0], "https://api.resend.com/emails")
        payload = post.call_args.kwargs["json"]
        self.assertEqual(payload["to"], [user.email])
        self.assertEqual(payload["from"], "Medicine-Timing <test@example.test>")
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        match = re.search(r"https://[^\s]+/password/reset/[^\s]+", payload["text"])
        self.assertIsNotNone(match)
        token_path = urlsplit(match.group()).path
        reset_page = self.client.get(token_path, secure=True, follow=True)
        action = reset_page.request["PATH_INFO"]
        self.assertIn("/set-password/", action)
        password = "Replacement-pass-345!"
        response = self.client.post(action, {"new_password1":password, "new_password2":password}, secure=True)
        self.assertEqual(response.status_code, 302)
        user.refresh_from_db()
        self.assertTrue(user.check_password(password))
        self.assertContains(self.client.get(token_path, secure=True, follow=True), "expired or used")

    @patch("core.email_backend.requests.post")
    def test_reset_skips_ineligible_accounts_and_keeps_failures_private(self, post):
        users = get_user_model().objects
        inactive = users.create_user("disabled", "inactive@example.test", "test-password", is_active=False)
        passwordless = users.create_user("external", "external@example.test", password=None)
        for email in ("unknown@example.test", inactive.email, passwordless.email):
            with self.assertLogs("accounts.forms", level="INFO") as logs:
                response = self.client.post(reverse("password_reset"), {"email": email}, secure=True)
            self.assertRedirects(response, reverse("password_reset_done"))
            self.assertIn("no eligible account", logs.output[0])
            self.assertNotIn(email, logs.output[0])
        post.assert_not_called()
        self.assertFalse(EmailLog.objects.exists())

        user = users.create_user("active", "active@example.test", "test-password")
        post.return_value = Mock(status_code=403, text="private provider diagnostics")
        with self.assertLogs("accounts.forms", level="WARNING") as logs:
            response = self.client.post(reverse("password_reset"), {"email": user.email}, secure=True)
        self.assertRedirects(response, reverse("password_reset_done"))
        post.assert_called_once()
        log = EmailLog.objects.get(template_slug="password_reset")
        self.assertEqual(log.status, EmailLog.Status.FAILED)
        self.assertEqual(log.error_detail, "ResendDeliveryError")
        self.assertNotIn(user.email, logs.output[0])
        self.assertNotIn("/password/reset/", logs.output[0])

    @patch("administration.services.send_mail", return_value=0)
    def test_admin_reset_does_not_report_success_when_no_message_was_sent(self, send):
        users = get_user_model().objects
        staff = users.create_superuser("staff", "staff@example.test", "test-password")
        member = users.create_user("member", "member@example.test", "test-password")
        self.client.force_login(staff)
        url = reverse("admin-account-detail", args=[member.pk])
        with self.assertLogs("accounts.forms", level="WARNING"):
            response = self.client.post(url, {"action": "send_reset_email"}, follow=True, secure=True)
        self.assertContains(response, "Reset email could not be sent")
        send.assert_called_once()
        log = EmailLog.objects.get(template_slug="password_reset")
        self.assertEqual(log.status, EmailLog.Status.FAILED)
        self.assertEqual(log.sent_by, staff)
        self.assertFalse(AuditLog.objects.filter(action__startswith="Sent password reset").exists())

    @patch("core.email_backend.requests.post")
    def test_provider_failure_does_not_expose_response_body(self, post):
        post.return_value = Mock(status_code=403, text="private provider diagnostics")
        message = EmailMessage("Test", "Body", to=["member@example.test"])
        with self.assertRaisesRegex(ResendDeliveryError, r"\(HTTP 403\)"):
            message.send()
        quiet = EmailMessage("Test", "Body", to=["member@example.test"])
        self.assertEqual(quiet.send(fail_silently=True), 0)
