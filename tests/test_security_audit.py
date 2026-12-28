from datetime import date
import json
import re
import tempfile
from io import BytesIO

from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from pypdf import PdfWriter
from pypdf.actions import JavaScript

from accounts.models import User, VerifiedContact
from administration.models import EmailLog, SiteContent, SupportTicket
from administration.services import sanitize_header_text
from medicines.models import Medicine
from reports.models import GeneratedReport


class SecurityAuditRegressionTests(TestCase):
    def test_anonymous_login_bootstrap_is_limited(self):
        from core.security import rate_key
        cache.set(rate_key("identity-bootstrap", "127.0.0.1"), 60)
        response = self.client.get("/api/v1/auth/login/")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "60")
        self.assertEqual(self.client.get("/api/v1/auth/login/", REMOTE_ADDR="192.0.2.1").status_code, 200)

    def test_mobile_and_browser_share_login_limit(self):
        from core.security import over_limit
        for _ in range(7):
            over_limit("login-account", self.member.email, 8)
        credentials = {"email": self.member.email.upper(), "password": "incorrect"}
        self.assertEqual(self.client.post("/login/", credentials).status_code, 200)
        response = self.client.post("/api/v1/auth/login/", credentials, content_type="application/json")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response["Retry-After"], "300")

    def test_login_clears_only_account_counter(self):
        from core.security import rate_key
        key = rate_key("login-account", self.member.email)
        cache.set(key, 4)
        result = self.client.post("/api/v1/auth/login/", {
            "email": self.member.email, "password": "StrongMemberPass!99"
        }, content_type="application/json")
        self.assertEqual(result.status_code, 200)
        self.assertIsNone(cache.get(key))
        self.assertEqual(cache.get(rate_key("login-ip", "127.0.0.1")), 1)

    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_superuser(
            "sec_owner", "sec-owner@example.test", "StrongOwnerPass!99"
        )
        self.member = User.objects.create_user(
            "sec_member", "sec-member@example.test", "StrongMemberPass!99"
        )
        self.other = User.objects.create_user(
            "sec_other", "sec-other@example.test", "StrongOtherPass!99"
        )

    def tearDown(self):
        cache.clear()

    def test_malicious_and_invalid_pdfs_rejected_in_site_content(self):
        self.client.force_login(self.owner)

        writer_js = PdfWriter()
        writer_js.add_blank_page(width=200, height=200)
        writer_js.add_open_action(JavaScript("app.alert(1);"))
        js_buf = BytesIO()
        writer_js.write(js_buf)

        writer_enc = PdfWriter()
        writer_enc.add_blank_page(width=200, height=200)
        writer_enc.encrypt("secret")
        enc_buf = BytesIO()
        writer_enc.write(enc_buf)

        bad_pdfs = [
            ("fake.pdf", b"%PDF-1.4 fake payload"),
            ("js.pdf", js_buf.getvalue()),
            ("encrypted.pdf", enc_buf.getvalue()),
        ]

        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir, PRIVATE_MEDIA_ROOT=media_dir, SUPABASE_URL=""):
                for idx, (filename, content) in enumerate(bad_pdfs):
                    doc = SimpleUploadedFile(filename, content, content_type="application/pdf")
                    resp = self.client.post(
                        reverse("admin-content"),
                        {
                            "kind": "page",
                            "page": "about",
                            "title": f"Blocked PDF {idx}",
                            "body": "Body text",
                            "document_upload": doc,
                            "position": "0",
                        },
                    )
                    self.assertEqual(resp.status_code, 400)
                    self.assertFalse(SiteContent.objects.filter(title=f"Blocked PDF {idx}").exists())

    def test_crlf_email_header_injection_blocked(self):
        self.assertEqual(sanitize_header_text("Hello\r\nBcc: evil@example.test"), "Hello Bcc: evil@example.test")

        resp = self.client.post(
            reverse("contact"),
            {
                "email": "visitor@example.test",
                "subject": "Question\r\nBcc: evil@example.test",
                "message": "Hello support team.",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(SupportTicket.objects.filter(email="visitor@example.test").exists())

        self.client.force_login(self.owner)
        admin_resp = self.client.post(
            reverse("admin-emails"),
            {
                "recipient": "check@example.test",
                "subject": "Probe\nBcc: evil@example.test",
                "body": "Body",
            },
        )
        self.assertEqual(admin_resp.status_code, 400)
        self.assertEqual(EmailLog.objects.count(), 0)

    def test_personal_export_excludes_binary_report_content(self):
        GeneratedReport.objects.create(
            user=self.member,
            start=date(2026, 1, 1),
            end=date(2026, 1, 7),
            path="weekly.pdf",
            content=b"%PDF-1.4\x00\xff\xfe",
        )
        self.client.force_login(self.member)
        resp = self.client.get(reverse("personal-export"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")
        payload = json.loads(resp.content.decode("utf-8"))
        self.assertIn("reports.GeneratedReport", payload)
        self.assertEqual(len(payload["reports.GeneratedReport"]), 1)
        self.assertNotIn("content", payload["reports.GeneratedReport"][0])

    def test_otp_verify_locks_out_after_five_wrong_attempts(self):
        self.client.force_login(self.member)
        url = "/identity/email/"
        start = self.client.post(url)
        self.assertEqual(start.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)
        real_code = re.search(r"[0-9]{6}", mail.outbox[0].body).group(0)
        wrong_code = "000000" if real_code != "000000" else "999999"

        for _ in range(5):
            self.client.post(url, {"code": wrong_code})

        retry_real = self.client.post(url, {"code": real_code})
        self.assertEqual(retry_real.status_code, 302)
        self.assertFalse(VerifiedContact.objects.filter(user=self.member).exists())

    def test_nfkc_login_normalization_and_admin_2fa_rate_limit(self):
        fullwidth_user = "\uff53\uff45\uff43_\uff4d\uff45\uff4d\uff42\uff45\uff52"
        resp = self.client.post(
            reverse("login"),
            {"email": fullwidth_user, "password": "StrongMemberPass!99"},
        )
        self.assertRedirects(resp, reverse("dashboard"))
        self.client.logout()

        verify_url = reverse("admin-verify-2fa")
        for _ in range(12):
            r = self.client.post(verify_url, {"code": "000000"})
            self.assertNotEqual(r.status_code, 429)
        blocked = self.client.post(verify_url, {"code": "000000"})
        self.assertEqual(blocked.status_code, 429)

    def test_security_headers_and_long_search_queries(self):
        sw = self.client.get(reverse("service-worker"))
        self.assertEqual(sw.status_code, 200)
        self.assertEqual(sw.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(sw.headers.get("Cache-Control"), "no-cache")
        # Consume streaming responses through Django's test-client wrapper.
        # Manually closing a response fires request_finished and can close the
        # active PostgreSQL TestCase transaction connection.
        if sw.streaming:
            b"".join(sw.streaming_content)

        for route_name in ("login", "register", "admin-login"):
            resp = self.client.get(reverse(route_name))
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers.get("Cache-Control"), "private, no-store")
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")

        self.client.force_login(self.owner)
        for route_name in (
            "admin-dashboard",
            "admin-audit-export",
            "admin-database-export",
            "admin-ticket-export",
        ):
            resp = self.client.get(reverse(route_name))
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp.headers.get("Cache-Control"), "private, no-store")
            self.assertEqual(resp.headers.get("X-Content-Type-Options"), "nosniff")

        self.client.force_login(self.member)
        long_q = "a" * 300
        self.assertEqual(self.client.get(reverse("medicines"), {"q": long_q}).status_code, 200)
        self.assertEqual(self.client.get(reverse("reminders"), {"q": long_q}).status_code, 200)
        self.assertEqual(self.client.get("/api/v1/medications/", {"q": long_q}).status_code, 200)

    def test_idor_and_privilege_escalation_blocked(self):
        med = Medicine.objects.create(
            user=self.other,
            name="Private Med",
            category="Tablet",
            dosage="10 mg",
            frequency="Daily",
            start=date(2026, 1, 1),
        )
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("medicine-detail", args=[med.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("admin-dashboard")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin-database-export")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin-audit-export")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin-emails")).status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get(reverse("admin-dashboard")).status_code, 302)
        self.assertEqual(self.client.get(reverse("admin-database-export")).status_code, 302)
