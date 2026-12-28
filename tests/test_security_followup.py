import json
import re
from io import BytesIO
from unittest import mock

import requests
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.admin_security import PENDING_SESSION, VERIFIED_SESSION
from accounts.models import User
from administration.models import SiteSettings
from core.forms import PhotoField
from core.metadata import _safe_json_ld
from core.storage import remote, serve
from core.storage_security import storage_origin
from reports.forms import ReportUploadForm


@override_settings(ADMIN_MFA_REQUIRED=True, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class AdminVerificationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.password = "SyntheticStaff!Password42"
        self.staff = User.objects.create_superuser("security-owner", "owner@example.test", self.password)

    def tearDown(self):
        cache.clear()

    def start(self, path="/admin/sign-in/", next_path="/admin-dashboard/", client=None):
        client = client or self.client
        return client.post(path, {"username": self.staff.username, "password": self.password, "next": next_path})

    def code(self):
        return re.search(r"code is: ([0-9]{6})", mail.outbox[-1].body).group(1)

    def verify(self, code, client=None):
        return (client or self.client).post(reverse("admin-verify-2fa"), {"code": code})

    def test_django_admin_uses_same_mfa_and_preserves_destination(self):
        self.assertEqual(reverse("admin:login"), "/django-admin/login/")
        response = self.start("/django-admin/login/", "/django-admin/")
        self.assertRedirects(response, reverse("admin-verify-2fa"))
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(self.client.get("/django-admin/").status_code, 302)
        response = self.verify(self.code())
        self.assertRedirects(response, "/django-admin/")
        self.assertEqual(self.client.session[VERIFIED_SESSION], str(self.staff.pk))
        self.assertEqual(self.client.get("/admin-dashboard/").status_code, 200)

    def test_existing_password_only_session_cannot_access_either_portal(self):
        for route in ("/admin-dashboard/", "/django-admin/", "/admin-dashboard/database/export/"):
            self.client.force_login(self.staff)
            response = self.client.get(route)
            self.assertRedirects(response, "/admin/sign-in/?next=" + route,
                                 fetch_redirect_response=False)
            self.assertNotIn("_auth_user_id", self.client.session)

    def test_email_absent_and_delivery_failure_fail_closed(self):
        with mock.patch("administration.services.send_logged_email", return_value=False):
            self.assertEqual(self.start().status_code, 503)
        self.assertNotIn(PENDING_SESSION, self.client.session)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.staff.email = ""
        self.staff.save(update_fields=["email"])
        self.assertEqual(self.start().status_code, 403)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_attempt_limit_does_not_refresh_expiry_and_token_cannot_be_reused(self):
        self.assertEqual(self.start().status_code, 302)
        token = self.client.session[PENDING_SESSION]
        actual = self.code()
        other = "000000" if actual != "000000" else "111111"
        for _ in range(5):
            self.assertEqual(self.verify(other).status_code, 200)
        self.assertRedirects(self.verify(actual), reverse("admin-login"))
        self.assertIsNone(cache.get("admin2fa:" + token))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_successful_code_is_single_use_and_password_change_invalidates_pending(self):
        self.start()
        actual = self.code()
        token = self.client.session[PENDING_SESSION]
        self.assertRedirects(self.verify(actual), reverse("admin-dashboard"))
        self.assertIsNone(cache.get("admin2fa:" + token))
        self.client.logout()
        self.start()
        actual = self.code()
        self.staff.set_password("AnotherSyntheticPassword!43")
        self.staff.save(update_fields=["password"])
        self.assertRedirects(self.verify(actual), reverse("admin-login"))
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_issuance_rate_limit_is_shared_across_admin_portals(self):
        for path in ("/django-admin/login/", "/admin/sign-in/", "/django-admin/login/"):
            self.assertEqual(self.start(path).status_code, 302)
        self.assertEqual(self.start().status_code, 429)
        self.assertEqual(len(mail.outbox), 3)

    def test_production_mfa_cannot_be_disabled_in_site_settings(self):
        from administration.forms import SiteSettingsForm
        config = SiteSettings.objects.create(require_admin_2fa=False)
        field = SiteSettingsForm(instance=config).fields["require_admin_2fa"]
        self.assertTrue(field.disabled)
        self.assertEqual(self.start().status_code, 302)

    @override_settings(ADMIN_MFA_REQUIRED=False)
    def test_site_opt_in_is_consistent_in_development(self):
        SiteSettings.objects.create(require_admin_2fa=True)
        self.assertEqual(self.start("/django-admin/login/").status_code, 302)
        self.assertNotIn("_auth_user_id", self.client.session)


class MetadataAndImageTests(SimpleTestCase):
    def test_json_ld_uses_framework_escape_and_preserves_valid_json(self):
        hostile = '</script><script>alert("fixture")</script>&\u2028'
        markup = str(_safe_json_ld({"name": hostile}, 'nonce" data-extra="bad'))
        self.assertIn('type="application/ld+json"', markup)
        self.assertIn('nonce="nonce&quot; data-extra=&quot;bad"', markup)
        self.assertEqual(markup.count("</script>"), 1)
        self.assertNotIn("<script>alert", markup)
        parsed = json.loads(markup.split(">", 1)[1].removesuffix("</script>"))
        self.assertEqual(parsed["name"], hostile)

    @staticmethod
    def upload(fmt, name):
        with BytesIO() as stream:
            Image.new("RGB", (3, 3)).save(stream, fmt)
            return SimpleUploadedFile(name, stream.getvalue(), content_type="image/jpeg")

    def test_photo_decoders_accept_only_actual_allowed_formats(self):
        for fmt, suffix in (("JPEG", "jpg"), ("PNG", "png"), ("WEBP", "webp")):
            photo = PhotoField().clean(self.upload(fmt, "photo." + suffix))
            self.assertEqual(photo.image.format, fmt)
            self.assertEqual(photo.tell(), 0)
        with self.assertRaises(ValidationError):
            PhotoField().clean(self.upload("TIFF", "pretending.jpg"))

    def test_report_decoder_rejects_renamed_tiff(self):
        rejected = ReportUploadForm({"title": "Fixture"}, {"file": self.upload("TIFF", "renamed.png")})
        self.assertFalse(rejected.is_valid())
        accepted = ReportUploadForm({"title": "Fixture"}, {"file": self.upload("PNG", "photo.png")})
        self.assertTrue(accepted.is_valid(), accepted.errors)


@override_settings(SUPABASE_URL="https://project.supabase.co",
                   SUPABASE_STORAGE_KEY="fixture-only-value",
                   SUPABASE_STORAGE_TRUSTED_HOST="")
class StorageTransportTests(SimpleTestCase):
    def test_origin_rejects_untrusted_and_malformed_values(self):
        self.assertEqual(storage_origin("https://project.supabase.co/"), "https://project.supabase.co")
        self.assertEqual(storage_origin("https://storage.example.test", "storage.example.test"),
                         "https://storage.example.test")
        for value in ("http://project.supabase.co", "https://untrusted.example.test",
                      "https://project.supabase.co.evil.example", "https://project.supabase.co@evil.example",
                      "https://project.supabase.co:8080", "https://project.supabase.co/path",
                      "https://project.supabase.co?x=1", "https://project.supabase.co#fragment"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                storage_origin(value)

    @mock.patch("core.storage.requests.request")
    def test_storage_redirect_is_not_followed(self, send):
        send.return_value.status_code = 307
        with self.assertRaises(RuntimeError):
            remote("POST", "object/reports/file.pdf", b"fixture")
        send.assert_called_once()
        self.assertFalse(send.call_args.kwargs["allow_redirects"])
        self.assertEqual(send.call_args.args[1], "https://project.supabase.co/storage/v1/object/reports/file.pdf")
        self.assertNotIn("verify", send.call_args.kwargs)

    @mock.patch("core.storage.requests.request")
    def test_rejects_path_traversal_before_sending_credentials(self, send):
        with self.assertRaises(ValueError):
            remote("POST", "object/reports/../file.pdf", b"fixture")
        send.assert_not_called()

    @mock.patch("core.storage.remote")
    def test_signed_url_is_bound_to_expected_origin_and_object(self, fetch):
        for invalid in ("https://evil.example/object/sign/reports/file.pdf?token=f",
                        "//evil.example/object/sign/reports/file.pdf?token=f",
                        "/object/sign/reports/other.pdf?token=f"):
            fetch.return_value = {"signedURL": invalid}
            with self.assertRaises(RuntimeError):
                serve("reports", "file.pdf")
        fetch.return_value = {"signedURL": "/object/sign/reports/file.pdf?token=fixture"}
        response = serve("reports", "file.pdf")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "https://project.supabase.co/storage/v1/object/sign/reports/file.pdf?token=fixture")
        self.assertEqual(response["Cache-Control"], "private, no-store")
