from importlib import import_module
from unittest import mock, skipUnless
from uuid import uuid4
from datetime import date

import requests
from cryptography.exceptions import InvalidTag
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.test import Client, TestCase, SimpleTestCase, override_settings
from django.urls import reverse

from accounts.models import User
from core.management.commands.verify_security import managed_tables, database_findings
from core.security import rate_key
from medicines.models import Medicine
from reports.protection import seal, unseal

MIGRATION = import_module("core.migrations.0002_protect_all_app_tables")


class ReportAndSchemaTests(SimpleTestCase):
    def test_all_managed_tables_are_in_migration(self):
        # A new model must have a new restriction migration and update this guard.
        self.assertEqual(managed_tables(), set(MIGRATION.TABLES))

    @override_settings(REPORT_ENCRYPTION_KEY="synthetic-current-report-key-001122334455",
                       REPORT_LEGACY_ENCRYPTION_KEY="synthetic-legacy-report-key-001122334455")
    def test_encryption_integrity_owner_binding_and_legacy_key(self):
        owner = uuid4()
        data = b"synthetic report contents"
        with override_settings(REPORT_ENCRYPTION_KEY=settings.REPORT_LEGACY_ENCRYPTION_KEY):
            old = seal(data, owner)
        encrypted = seal(data, owner)
        self.assertNotEqual(encrypted, seal(data, owner))
        self.assertNotIn(data, encrypted)
        self.assertEqual(unseal(encrypted, owner), data)
        self.assertEqual(unseal(old, owner), data)
        with self.assertRaises(InvalidTag):
            unseal(encrypted, uuid4())
        with self.assertRaises(InvalidTag):
            unseal(encrypted[:-1] + bytes([encrypted[-1] ^ 1]), owner)
        with override_settings(REPORT_LEGACY_ENCRYPTION_KEY=""):
            with self.assertRaises(InvalidTag):
                unseal(old, owner)


@skipUnless(connection.vendor == "postgresql", "Requires PostgreSQL")
class PostgreSQLRLSTests(TestCase):
    def test_real_catalog_and_backend_access(self):
        self.assertEqual(database_findings(), [])
        user = User.objects.create_user("rls-owner", "rls-owner@example.test", "Strong!Password99")
        self.assertTrue(User.objects.filter(pk=user.pk).exists())

    def test_reapply_protection_revokes_table_and_column_grants(self):
        with connection.cursor() as cursor:
            cursor.execute("SELECT rolname FROM pg_roles WHERE rolname IN ('anon','authenticated')")
            roles = {row[0] for row in cursor.fetchall()}
            if roles != {"anon", "authenticated"}:
                self.skipTest("CI creates Supabase-style roles before migrations")
            cursor.execute("GRANT SELECT ON TABLE users TO anon")
            cursor.execute("GRANT SELECT (email) ON TABLE users TO authenticated")
        with connection.schema_editor(atomic=False) as schema_editor:
            MIGRATION.protect(None, schema_editor)
        self.assertEqual(database_findings(), [])


@override_settings(SIGNUP_BOT_PROTECTION=True, TURNSTILE_SITE_KEY="synthetic-public-site-key",
                   TURNSTILE_SECRET_KEY="synthetic-private-test-key")
class SignupProtectionTests(TestCase):
    def setUp(self):
        cache.clear()
        self.payload = {"full_name": "Synthetic User", "email": "new@example.test",
                        "mobile": "9876543210", "consent": True,
                        "password1": "Strong!Password99", "password2": "Strong!Password99"}

    def tearDown(self):
        cache.clear()

    def submit(self, api, token=None, client=None):
        client = client or self.client
        data = self.payload.copy()
        if token is not None:
            data["signup_token" if api else "cf-turnstile-response"] = token
        if api:
            return client.post("/api/v1/auth/register/", data, content_type="application/json")
        return client.post("/register/", data)

    def test_both_paths_reject_missing_or_oversized_token_without_provider_call(self):
        with mock.patch("accounts.signup.requests.post") as post:
            for api in (True, False):
                for token in (None, "x" * 2049):
                    response = self.submit(api, token)
                    self.assertEqual(response.status_code, 400 if api else 200)
            self.assertFalse(User.objects.filter(email=self.payload["email"]).exists())
            post.assert_not_called()

    @mock.patch("accounts.signup.requests.post")
    def test_both_paths_reject_provider_failure_and_invalid_claims(self, post):
        post.return_value.status_code = 200
        for api in (True, False):
            for claims in ({"success": False}, {"success": True, "action": "login", "hostname": "testserver"},
                           {"success": True, "action": "signup", "hostname": "other.example.test"}):
                post.return_value.json.return_value = claims
                self.assertEqual(self.submit(api, "invalid").status_code, 400 if api else 200)
        post.side_effect = requests.Timeout
        self.assertEqual(self.submit(True, "timeout").status_code, 400)
        self.assertFalse(User.objects.filter(email=self.payload["email"]).exists())

    @mock.patch("accounts.signup.requests.post")
    def test_verified_api_signup_and_provider_replay_rejection(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"success": True, "action": "signup", "hostname": "testserver"}
        self.assertEqual(self.submit(True, "valid").status_code, 201)
        self.assertTrue(User.objects.get(email=self.payload["email"]).check_password(self.payload["password1"]))
        self.assertFalse(post.call_args.kwargs["allow_redirects"])
        post.return_value.json.return_value = {"success": False, "error-codes": ["timeout-or-duplicate"]}
        self.payload["email"] = "other@example.test"
        self.assertEqual(self.submit(False, "valid", Client()).status_code, 200)
        self.assertFalse(User.objects.filter(email=self.payload["email"]).exists())

    @mock.patch("accounts.signup.requests.post")
    def test_verified_web_signup(self, post):
        post.return_value.status_code = 200
        post.return_value.json.return_value = {"success": True, "action": "signup", "hostname": "testserver"}
        self.assertEqual(self.submit(False, "valid").status_code, 302)

    @override_settings(TURNSTILE_SECRET_KEY="")
    def test_missing_secret_fails_closed(self):
        self.assertEqual(self.submit(True, "anything").status_code, 400)
        self.assertFalse(User.objects.filter(email=self.payload["email"]).exists())

    def test_widget_and_csp_only_on_registration(self):
        response = self.client.get("/register/")
        self.assertContains(response, settings.TURNSTILE_SITE_KEY)
        self.assertNotContains(response, settings.TURNSTILE_SECRET_KEY)
        self.assertIn("https://challenges.cloudflare.com", response["Content-Security-Policy"])
        self.assertNotIn("https://challenges.cloudflare.com", self.client.get("/login/")["Content-Security-Policy"])
        self.assertTrue(self.client.get("/api/v1/auth/login/").json()["signup_browser_required"])


class AdminEmailAndAccessTests(TestCase):
    def setUp(self):
        cache.clear()
        self.staff = User.objects.create_superuser("security-staff", "staff@example.test", "Strong!Password99")
        self.member = User.objects.create_user("security-member", "member@example.test", "Strong!Password99")
        self.client.force_login(self.staff)

    def tearDown(self):
        cache.clear()

    def send(self, recipient):
        return self.client.post(reverse("admin-emails"), {"recipient": recipient, "subject": "Test", "body": "Test"})

    @mock.patch("administration.management_views.send_logged_email", return_value=False)
    def test_recipient_and_actor_limit_counts_failed_sends(self, send):
        for _ in range(3):
            self.assertEqual(self.send("target@example.test").status_code, 302)
        fourth = self.send("TARGET@example.test")
        self.assertEqual(fourth.status_code, 429)
        self.assertIn("Retry-After", fourth)
        self.assertEqual(self.send("different@example.test").status_code, 302)
        self.assertEqual(self.send("another@example.test").status_code, 429)
        self.assertEqual(send.call_count, 4)

    @mock.patch("administration.management_views.send_logged_email")
    def test_global_limit_and_member_denied(self, send):
        cache.set(rate_key("admin-test-email-global", "all"), 50, 3600)
        self.assertEqual(self.send("target@example.test").status_code, 429)
        self.client.force_login(self.member)
        self.assertEqual(self.send("target@example.test").status_code, 403)
        send.assert_not_called()

    @override_settings(SESSION_COOKIE_SECURE=True, CSRF_COOKIE_SECURE=True,
                       SESSION_COOKIE_HTTPONLY=True, CSRF_COOKIE_HTTPONLY=True,
                       SECURE_SSL_REDIRECT=True, SECURE_HSTS_SECONDS=31536000)
    def test_secure_transport_cookies_and_private_pages(self):
        self.client.logout()
        self.assertEqual(self.client.get("/login/").status_code, 301)
        response = self.client.get("/login/", secure=True)
        self.assertIn("max-age=31536000", response["Strict-Transport-Security"])
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
        self.assertEqual(response["X-Frame-Options"], "DENY")
        self.assertTrue(response.cookies["csrftoken"]["secure"])
        self.assertTrue(response.cookies["csrftoken"]["httponly"])
        login = self.client.post("/login/", {"email": self.member.email, "password": "Strong!Password99"}, secure=True)
        self.assertEqual(login.status_code, 302)
        cookie = login.cookies[settings.SESSION_COOKIE_NAME]
        self.assertTrue(cookie["secure"])
        self.assertTrue(cookie["httponly"])
        self.assertEqual(cookie["samesite"], "Lax")
        dashboard = self.client.get("/dashboard/", secure=True)
        self.assertEqual(dashboard["Cache-Control"], "private, no-store")
        self.assertEqual(self.client.get("/admin-dashboard/", secure=True).status_code, 403)

    def test_api_cross_account_record_denied(self):
        private = Medicine.objects.create(user=self.staff, name="Private", category="Tablet",
                                          dosage="1", frequency="Daily", start=date.today())
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(f"/api/v1/medications/{private.pk}/").status_code, 404)
