from datetime import timedelta
from uuid import uuid4

from cryptography.exceptions import InvalidTag
from django.core.cache import cache
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from accounts.models import Profile, User
from medicines.models import Medicine, Schedule
from notifications.models import Notification
from reminders.services import materialize
from reports.protection import seal, unseal


class Hardening(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("member", "member@example.test")
        Profile.objects.create(user=self.user, full_name="Member", mobile="+12025550100", consent_at=timezone.now())
        self.client.force_login(self.user)

    def test_private_response_and_nonce(self):
        page = self.client.get("/dashboard/")
        self.assertIn("no-store", page["Cache-Control"])
        self.assertEqual(page["Referrer-Policy"], "same-origin")
        nonce = page.wsgi_request.csp_nonce
        self.assertIn("'nonce-" + nonce + "'", page["Content-Security-Policy"])
        self.assertContains(page, 'nonce="' + nonce + '"')
        self.assertNotEqual(nonce, self.client.get("/login/").wsgi_request.csp_nonce)
        self.assertIn("no-store", self.client.get("/api/v1/dashboard/")["Cache-Control"])

    def test_report_cipher(self):
        payload = seal(b"private report", self.user.pk)
        self.assertEqual(unseal(payload, self.user.pk), b"private report")
        self.assertEqual(unseal(b"%PDF-legacy", self.user.pk), b"%PDF-legacy")
        with self.assertRaises(InvalidTag):
            unseal(payload, uuid4())

    def test_profile_fields_and_notification_scope(self):
        response = self.client.patch("/api/v1/profile/", {"is_staff": True}, content_type="application/json")
        self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff)
        other = User.objects.create_user("other", "other@example.test")
        for owner in (other, self.user):
            Notification.objects.create(user=owner, key="notice", title="Alert")
        response = self.client.post("/notifications/change/", {"action":"read-all"}, HTTP_ACCEPT="application/json")
        self.assertEqual(response.json(), {"ok":True})
        self.assertTrue(Notification.objects.get(user=self.user).read)
        self.assertFalse(Notification.objects.get(user=other).read)

    def test_signup_limit(self):
        self.client.logout()
        for _ in range(10):
            self.assertEqual(self.client.post("/register/",{}).status_code, 200)
        self.assertEqual(self.client.post("/register/",{}).status_code, 429)

    def test_month_grid_contains_dates_only(self):
        day = timezone.localdate().replace(day=1)
        self.client.get("/calendar/")
        grid = cache.get(f"month-grid:v1:{day.isoformat()}")
        self.assertIn(day, grid)
        self.assertTrue(all(type(d) is type(day) for d in grid))

    def test_repeated_materialization_has_bounded_query_count(self):
        med = Medicine.objects.create(user=self.user, name="Record", start=timezone.localdate())
        for hour in (8, 16):
            Schedule.objects.create(medicine=med, recurrence="daily", time=f"{hour}:00", zone="UTC")
        now = timezone.now() + timedelta(seconds=1)
        materialize(med.pk, now)
        count = med.reminders.count()
        self.assertGreater(count, 60)
        with CaptureQueriesContext(connection) as calls:
            materialize(med.pk, now)
        selects = [q for q in calls if q["sql"].lstrip().upper().startswith("SELECT")]
        self.assertEqual(len(selects), 3)
        self.assertEqual(med.reminders.count(), count)

    def test_announcement_deduplication(self):
        from administration.models import Announcement
        from core.maintenance import announcements
        Announcement.objects.create(title="Service news", body="Update", published=True)
        announcements()
        announcements()
        self.assertEqual(Notification.objects.filter(user=self.user, kind="system").count(), 1)

    def test_private_notification_delivery(self):
        from django.core import mail
        from notifications.models import ChannelPreference
        from notifications.tasks import send
        from accounts.models import Preferences
        ChannelPreference.objects.create(user=self.user, email=True)
        Preferences.objects.create(user=self.user, private_alerts=False)
        notice = Notification.objects.create(user=self.user, key="one", title="Private", body="Private text")
        send(notice.pk)
        send(notice.pk)
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn("Private text", mail.outbox[0].body)

    def test_reset_rate_limit_applies_across_source_ips(self):
        self.client.logout()
        for attempt in range(5):
            response = self.client.post(
                "/password/reset/", {"email": "unknown@example.test"},
                REMOTE_ADDR=f"192.0.2.{attempt + 1}",
            )
            self.assertEqual(response.status_code, 302)
        response = self.client.post(
            "/password/reset/", {"email": "Unknown@Example.Test"},
            REMOTE_ADDR="192.0.2.20",
        )
        self.assertEqual(response.status_code, 429)
