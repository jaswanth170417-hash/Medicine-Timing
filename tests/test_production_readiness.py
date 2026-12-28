from datetime import date, timedelta
from io import BytesIO, StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone

from accounts.models import User
from administration.backup_crypto import (
    POSTGRES_KIND, backup_key, decrypt_json, encrypt_json, encrypt_stream,
)
from administration.models import JobRun
from medicines.models import Medicine
from inventory.models import Inventory
from notifications.models import Notification, ChannelPreference


class BackupEncryptionTests(SimpleTestCase):
    def test_json_ciphertext_authentication_and_random_nonce(self):
        raw = b'{"synthetic": "private"}'
        a = encrypt_json(raw)
        self.assertNotIn(raw, a)
        self.assertNotEqual(a, encrypt_json(raw))
        self.assertEqual(decrypt_json(a), raw)
        for broken in (a[:-1], a[:-1] + bytes([a[-1] ^ 1]), b"not-a-backup"):
            with self.assertRaises(ValueError):
                decrypt_json(broken)

    def test_key_reuse_missing_and_wrong_key_fail_closed(self):
        encrypted = encrypt_json(b"fixture")
        for key in ("", settings.SECRET_KEY, settings.REPORT_ENCRYPTION_KEY):
            with override_settings(BACKUP_ENCRYPTION_KEY=key), self.assertRaises(ValueError):
                backup_key()
        with override_settings(BACKUP_ENCRYPTION_KEY="another-synthetic-backup-fixture-0123456789"):
            with self.assertRaises(ValueError):
                decrypt_json(encrypted)

    def test_streaming_backup_verify_extract_and_corruption(self):
        raw = b"PGDMP" + b"x" * (2 * 1024 * 1024 + 5)
        with TemporaryDirectory() as directory:
            encrypted = Path(directory) / "sample.mtbackup"
            with encrypted.open("wb") as output:
                encrypt_stream(BytesIO(raw), output, POSTGRES_KIND)
            self.assertNotIn(b"PGDMP", encrypted.read_bytes()[:100])
            call_command("verify_backup", encrypted, stdout=StringIO())
            target = Path(directory) / "recovery.dump"
            call_command("verify_backup", encrypted, extract_to=target, stdout=StringIO())
            self.assertEqual(target.read_bytes(), raw)
            self.assertEqual(target.stat().st_mode & 0o077, 0)
            with self.assertRaises(CommandError):
                call_command("verify_backup", encrypted, extract_to=target)
            encrypted.write_bytes(encrypted.read_bytes()[:-1])
            failed = Path(directory) / "failed.dump"
            with self.assertRaises(CommandError):
                call_command("verify_backup", encrypted, extract_to=failed)
            self.assertFalse(failed.exists())


class PaginationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("pageuser", "pageuser@example.test", "SyntheticPassword1!")
        other = User.objects.create_user("otheruser", "otheruser@example.test", "SyntheticPassword2!")
        for i in range(21):
            med = Medicine.objects.create(user=self.user, name=f"Test {i:02}", category="fixture",
                                          dosage="fixture", frequency="daily", start=date(2026, 1, 1))
            Inventory.objects.get_or_create(medicine=med, defaults={"initial": 10, "remaining": 10})
        Medicine.objects.create(user=other, name="Test private other", category="fixture",
                                dosage="fixture", frequency="daily", start=date(2026, 1, 1))
        self.client.force_login(self.user)

    def tearDown(self):
        cache.clear()

    def test_web_and_api_lists_have_twenty_owned_items_per_page(self):
        first = self.client.get("/medicines/", {"q": "Test"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(len(first.context["items"]), 20)
        self.assertContains(first, "q=Test")
        second = self.client.get("/medicines/", {"q": "Test", "page": "2"})
        self.assertEqual(len(second.context["items"]), 1)
        self.assertNotContains(second, "Test private other")
        api = self.client.get("/api/v1/medications/", {"q": "Test"})
        self.assertEqual(api.status_code, 200)
        self.assertEqual(api.json()["count"], 21)
        self.assertEqual(len(api.json()["results"]), 20)
        self.assertEqual(len(self.client.get("/api/v1/medications/?page=2").json()["results"]), 1)


class HealthTests(TestCase):
    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    @override_settings(BACKUP_DIR="")
    def test_readiness_is_anonymous_and_redacts_internal_details(self):
        response = self.client.get("/health/ready/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/health/reminders/").status_code, 503)
        for name in ("health-reminders", "notification-delivery"):
            JobRun.objects.create(job=name, last_success=timezone.now())
        self.assertEqual(self.client.get("/health/reminders/").status_code, 200)
        JobRun.objects.filter(job="health-reminders").update(last_success=timezone.now() - timedelta(minutes=6))
        response = self.client.get("/health/reminders/")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"status": "unavailable"})

    @override_settings(BACKUP_DIR="")
    def test_aged_pending_delivery_makes_operations_unhealthy(self):
        from core.health import operational_findings
        for name in ("health-reminders", "notification-delivery"):
            JobRun.objects.create(job=name, last_success=timezone.now())
        user = User.objects.create_user("health-fixture", "health@example.test", "SyntheticPassword1!")
        ChannelPreference.objects.update_or_create(user=user, defaults={"email": True})
        notice = Notification.objects.create(user=user, title="Fixture", body="Synthetic")
        Notification.objects.filter(pk=notice.pk).update(created_at=timezone.now() - timedelta(minutes=10))
        self.assertIn("notification-backlog", operational_findings())
        Notification.objects.filter(pk=notice.pk).update(email_sent=True)
        self.assertNotIn("notification-backlog", operational_findings())

    @override_settings(HEALTH_CHECK_ALERT_EMAIL="operator@example.test")
    @patch("core.management.commands.check_operations.send_mail", return_value=1)
    @patch("core.management.commands.check_operations.operational_findings", return_value=["cache"])
    def test_alert_deduplicated_and_failure_is_nonzero(self, findings, send):
        for _ in range(2):
            with self.assertRaises(CommandError):
                call_command("check_operations", alert=True, stdout=StringIO(), stderr=StringIO())
        self.assertEqual(send.call_count, 1)
        self.assertEqual(send.call_args.args[3], ["operator@example.test"])
        findings.return_value = []
        call_command("check_operations", alert=True, stdout=StringIO())
        self.assertIsNone(cache.get("operations:alert"))
