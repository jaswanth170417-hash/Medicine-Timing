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
    BREVO_API_KEY="",
    BREVO_FROM_EMAIL="",
)
class ResendEmailTests(TestCase):
    def setUp(self):
        cache.clear()

    @override_settings(BREVO_API_KEY="brevo-test-key", BREVO_FROM_EMAIL="sender@example.test")
    @patch("core.email_backend.requests.post")
    def test_opted_in_appointment_and_refill_mail(self, post):
        from accounts.models import Preferences, VerifiedContact
        from notifications.models import ChannelPreference, Notification
        from notifications.tasks import send

        post.return_value = Mock(status_code=201, json=lambda: {"messageId": "accepted"})
        user = get_user_model().objects.create_user("alerts", "alerts@example.test")
        prefs = Preferences.objects.create(user=user, private_alerts=False)
        VerifiedContact.objects.create(user=user, email=user.email)
        channels = ChannelPreference.objects.create(user=user, email=False)
        for kind in ("appointment", "followup", "refill"):
            notice = Notification.objects.create(user=user, kind=kind, key=kind, body="Private details")
            send(notice.pk)
            if kind == "appointment":
                post.assert_not_called()
                channels.email = True
                channels.save()
                send(notice.pk)
            send(notice.pk)
            self.assertEqual(post.call_args.args[0], "https://api.brevo.com/v3/smtp/email")
            self.assertIn("Private details", post.call_args.kwargs["json"]["textContent"])
        self.assertEqual(post.call_count, 3)
        prefs.private_alerts = True
        prefs.save()
        notice = Notification.objects.create(user=user, kind="refill", key="private", body="Private details")
        send(notice.pk)
        self.assertNotIn("Private details", post.call_args.kwargs["json"]["textContent"])
        self.assertEqual(post.call_args.kwargs["json"]["subject"], "Medicine-Timing reminder")

    @override_settings(RESEND_FROM_EMAIL="Medicine-Timing <onboarding@resend.dev>")
    def test_test_sender_warning_is_independent_of_account_existence(self):
        self.assertContains(self.client.get(reverse("password_reset")), "designated test mailbox")
        response = self.client.post(reverse("password_reset"), {"email": "unknown@example.test"}, follow=True)
        self.assertContains(response, "designated test mailbox")
        self.assertNotContains(response, "Check your email")

    @override_settings(
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        BREVO_API_KEY="configured", BREVO_FROM_EMAIL="sender@example.test",
    )
    @patch("core.email_backend.requests.post")
    def test_local_outbox_keeps_password_resets_off_the_network(self, post):
        from django.core import mail

        user = get_user_model().objects.create_user("local", "local@example.test", "Random-test-928!")
        self.client.post(reverse("password_reset"), {"email": user.email})
        post.assert_not_called()
        self.assertEqual(mail.outbox[0].to, [user.email])

    @override_settings(
        RESEND_FROM_EMAIL="Medicine-Timing <onboarding@resend.dev>",
        BREVO_API_KEY="brevo-test-key", BREVO_FROM_EMAIL="sender@example.test",
    )
    @patch("core.email_backend.requests.post")
    def test_brevo_reset_reaches_each_registered_address(self, post):
        post.return_value = Mock(status_code=201, json=lambda: {"messageId": "<accepted@example.test>"})
        for address in ("first@example.test", "second@other.test"):
            user = get_user_model().objects.create_user(address, address, "Random-test-928!")
            response = self.client.post(
                reverse("password_reset"), {"email": address}, secure=True, follow=True,
            )
            self.assertContains(response, "Check your email")
            self.assertEqual(post.call_args.args[0], "https://api.brevo.com/v3/smtp/email")
            options = post.call_args.kwargs
            self.assertFalse(options["allow_redirects"])
            self.assertEqual(options["headers"], {"api-key": "brevo-test-key"})
            payload = options["json"]
            self.assertEqual(payload["sender"], {"name": "Medicine-Timing", "email": "sender@example.test"})
            self.assertEqual(payload["to"], [{"email": user.email}])
            link = re.search(r"https://[^\s]+/password/reset/[^\s]+", payload["textContent"])
            self.assertIsNotNone(link)
            self.assertIn("/set-password/", self.client.get(urlsplit(link.group()).path, secure=True).url)
        self.assertEqual(post.call_count, 2)
        self.assertEqual(EmailLog.objects.filter(status=EmailLog.Status.SENT).count(), 2)
        post.return_value = Mock(status_code=200, json=lambda: {"id": "resend-message"})
        EmailMessage("Other notification", "Body", to=["member@example.test"]).send()
        self.assertEqual(post.call_args.args[0], "https://api.resend.com/emails")

    @override_settings(BREVO_API_KEY="brevo-test-key", BREVO_FROM_EMAIL="sender@example.test")
    @patch("core.email_backend.requests.post")
    def test_rejected_brevo_reset_is_private_and_not_retried_via_another_provider(self, post):
        user = get_user_model().objects.create_user("member", "member@example.test", "Random-test-928!")
        post.return_value = Mock(status_code=403, text="private diagnostics")
        with self.assertLogs("accounts.forms", level="WARNING"):
            response = self.client.post(reverse("password_reset"), {"email": user.email}, secure=True)
        self.assertRedirects(response, reverse("password_reset_done"))
        post.assert_called_once()
        log = EmailLog.objects.get(template_slug="password_reset")
        self.assertEqual(log.status, EmailLog.Status.FAILED)
        self.assertEqual(log.error_detail, "BrevoDeliveryError")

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
