from datetime import date, time
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.test import RequestFactory, TestCase
from django.urls import reverse

from accounts.models import User
from administration.content import (
    SITE_CONTENT_CACHE_KEY,
    SITE_SETTINGS_CACHE_KEY,
    public_content,
    site_settings,
)
from administration.models import SiteContent, SiteSettings
from appointments.models import Appointment, Doctor
from medicines.models import Medicine
from reminders.models import Reminder


class PerformanceOptimizationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_superuser(
            "perf_owner", "perf-owner@example.test", "StrongPerfPass!99"
        )
        self.member = User.objects.create_user(
            "perf_member", "perf-member@example.test", "StrongPerfPass!99"
        )

    def tearDown(self):
        cache.clear()

    def test_site_settings_and_content_cache_and_signal_invalidation(self):
        SiteSettings.objects.create(name="Medicine-Timing")
        SiteContent.objects.create(
            kind=SiteContent.Kind.FAQ,
            title="Cached FAQ",
            body="Answer",
            published=True,
        )
        factory = RequestFactory()
        req1 = factory.get("/")
        req1.resolver_match = None

        with self.assertNumQueries(1):
            loaded = site_settings(req1)
            self.assertEqual(loaded.name, "Medicine-Timing")
            self.assertEqual(site_settings(req1).name, "Medicine-Timing")

        cache.set(SITE_SETTINGS_CACHE_KEY, loaded, timeout=300)
        loaded.name = "Updated Brand"
        loaded.save()
        self.assertIsNone(cache.get(SITE_SETTINGS_CACHE_KEY))

        cache.set(SITE_CONTENT_CACHE_KEY, [], timeout=300)
        item = SiteContent.objects.get(title="Cached FAQ")
        item.title = "Fresh FAQ"
        item.save()
        self.assertIsNone(cache.get(SITE_CONTENT_CACHE_KEY))

    def test_query_budgets_remain_bounded_on_hot_views(self):
        med = Medicine.objects.create(
            user=self.member,
            name="Vitamin D",
            category="Supplement",
            dosage="1000 IU",
            frequency="Daily",
            start=date(2026, 1, 1),
        )
        doc = Doctor.objects.create(user=self.member, name="Dr. Rao")
        Reminder.objects.create(
            medicine=med,
            scheduled="2026-12-18T08:00:00Z",
            due="2026-12-18T09:00:00Z",
            dosage="1000 IU",
        )
        Appointment.objects.create(
            user=self.member,
            doctor=doc,
            at="2026-12-20T10:00:00Z",
            kind="routine",
        )

        self.client.force_login(self.member)
        with self.assertNumQueries(10):
            resp = self.client.get(reverse("dashboard"))
            self.assertEqual(resp.status_code, 200)

        self.assertEqual(self.client.get(reverse("profile")).status_code, 200)
        with self.assertNumQueries(3):
            resp_profile = self.client.get(reverse("profile"))
            self.assertEqual(resp_profile.status_code, 200)

        self.client.force_login(self.owner)
        # Prime session middleware's _admin_last_seen write, then verify steady-state admin query counts
        self.assertEqual(self.client.get(reverse("admin-dashboard")).status_code, 200)
        with self.assertNumQueries(23):
            self.assertEqual(self.client.get(reverse("admin-dashboard")).status_code, 200)
        with self.assertNumQueries(14):
            self.assertEqual(self.client.get(reverse("admin-analytics")).status_code, 200)

    def test_frontend_static_optimizations_and_chart_deferral(self):
        css = (Path(settings.BASE_DIR) / "static/css/site.css").read_text(encoding="utf-8")
        self.assertNotIn("hero-art", css)
        self.assertNotIn("medtime-enter", css)
        self.assertIn(".sidebar :focus-visible", css)

        svg = (Path(settings.BASE_DIR) / "static/images/icons.svg").read_text(encoding="utf-8")
        self.assertNotIn("chevron-right", svg)

        self.client.force_login(self.member)
        invalid_reports = self.client.get(reverse("reports"), {"period": "custom"})
        self.assertEqual(invalid_reports.status_code, 200)
        self.assertNotContains(invalid_reports, "chart.umd.js")

    def test_overdue_reminders_reconcile_on_list_and_quick_action_redirects_back(self):
        from datetime import timedelta
        from django.utils import timezone

        med = Medicine.objects.create(
            user=self.member,
            name="Metformin",
            category="Tablet",
            dosage="500 mg",
            frequency="Daily",
            start=date(2026, 1, 1),
        )
        now = timezone.now()
        pending_rem = Reminder.objects.create(
            medicine=med,
            scheduled=now - timedelta(minutes=10),
            due=now - timedelta(minutes=10),
            dosage="500 mg",
        )
        missed_rem = Reminder.objects.create(
            medicine=med,
            scheduled=now - timedelta(minutes=settings.MISSED_AFTER_MINUTES + 15),
            due=now - timedelta(minutes=settings.MISSED_AFTER_MINUTES + 15),
            dosage="500 mg",
        )
        self.client.force_login(self.member)
        resp = self.client.get(reverse("reminders"))
        self.assertEqual(resp.status_code, 200)
        pending_rem.refresh_from_db()
        missed_rem.refresh_from_db()
        self.assertEqual(pending_rem.status, Reminder.Status.PENDING)
        self.assertEqual(missed_rem.status, Reminder.Status.MISSED)
        self.assertContains(resp, 'value="taken"')
        self.assertContains(resp, 'value="skipped"')
        self.assertContains(resp, 'value="snooze"')

        action_resp = self.client.post(
            reverse("reminder-detail", args=[pending_rem.pk]),
            {"action": "taken", "next": "list"},
        )
        self.assertRedirects(action_resp, reverse("reminders"))
        pending_rem.refresh_from_db()
        self.assertEqual(pending_rem.status, Reminder.Status.TAKEN)
