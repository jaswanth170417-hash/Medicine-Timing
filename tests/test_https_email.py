import re
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage
from django.test import TestCase, override_settings
from django.urls import reverse

from core.email_backend import ResendDeliveryError


@override_settings(
    EMAIL_BACKEND="core.email_backend.ResendEmailBackend",
    RESEND_API_KEY="test-only",
    RESEND_FROM_EMAIL="Medicine-Timing <test@example.test>",
)
class ResendEmailTests(TestCase):
    @patch("core.email_backend.requests.post")
    def test_password_reset_uses_https_backend_and_link_changes_password(self, post):
        post.return_value = Mock(status_code=200, json=lambda: {"id": "accepted-test-email"})
        user = get_user_model().objects.create_user(
            username="reset-demo", email="member@example.test", password="Initial-pass-943!",
        )
        response = self.client.post(reverse("password_reset"), {"email":user.email}, secure=True)
        self.assertEqual(response.status_code, 302)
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
    def test_provider_failure_does_not_expose_response_body(self, post):
        post.return_value = Mock(status_code=403, text="private provider diagnostics")
        message = EmailMessage("Test", "Body", to=["member@example.test"])
        with self.assertRaisesRegex(ResendDeliveryError, r"\(HTTP 403\)"):
            message.send()
        quiet = EmailMessage("Test", "Body", to=["member@example.test"])
        self.assertEqual(quiet.send(fail_silently=True), 0)
