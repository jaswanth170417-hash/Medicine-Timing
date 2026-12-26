from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit
from uuid import uuid4
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import TestCase
from django.urls import reverse

from administration.models import Announcement, AuditLog, SupportTicket
from notifications.models import Notification


class PageLinks(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.anchors = set()
        self.links = set()
        self.feed(content.decode("utf-8"))

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if attributes.get("id"):
            self.anchors.add(attributes["id"])
        attribute = {"a": "href", "link": "href", "script": "src", "img": "src"}.get(tag)
        if attribute and attributes.get(attribute):
            self.links.add(attributes[attribute])


class SiteNavigation(TestCase):
    def setUp(self):
        self.password = "steady-local-test-721!"
        self.user = get_user_model().objects.create_user("member@example.test", password=self.password)
        self.admin = get_user_model().objects.create_superuser(
            "operator@example.test", "operator@example.test", self.password
        )

    def assert_links(self, sources):
        checked = {}
        for source in sources:
            response = self.client.get(source)
            self.assertEqual(response.status_code, 200, source)
            for link in PageLinks(response.content).links:
                full = urlsplit(urljoin("http://testserver" + source, link))
                if full.netloc != "testserver" or full.scheme != "http":
                    continue
                with self.subTest(source=source, link=link):
                    if full.path.startswith("/static/"):
                        self.assertTrue(finders.find(full.path.removeprefix("/static/")))
                        continue
                    route = full.path + ("?" + full.query if full.query else "")
                    if route not in checked:
                        checked[route] = self.client.get(route, follow=True)
                    target = checked[route]
                    self.assertEqual(target.status_code, 200)
                    if full.fragment and target.headers.get("Content-Type", "").startswith("text/html"):
                        self.assertIn(unquote(full.fragment), PageLinks(target.content).anchors)

    @patch("requests.get")
    def test_public_member_and_admin_links(self, upstream):
        # The APK lives on GitHub. Exercise our streaming route offline.
        upstream.return_value.status_code = 200
        upstream.return_value.headers = {"Content-Length": "4"}
        upstream.return_value.iter_content.return_value = [b"PK00"]
        self.assert_links(["/", "/privacy/", "/terms/", "/login/", "/register/", "/password/reset/"])
        self.client.force_login(self.user)
        self.assert_links([
            "/dashboard/", "/medicines/", "/medicines/add/", "/appointments/", "/appointments/add/",
            "/reminders/", "/calendar/", "/calendar/?view=week", "/calendar/?view=day", "/inventory/",
            "/reports/", "/notifications/", "/profile/", "/password/change/", "/privacy/", "/terms/",
        ])
        self.client.force_login(self.admin)
        self.assert_links(["/admin-dashboard/"])

    def test_regular_login_honors_internal_return_path_only(self):
        self.assertRedirects(self.client.get(reverse("profile")), "/login/?next=/profile/", fetch_redirect_response=False)
        self.assertContains(self.client.get("/login/?next=/profile/"), 'name="next" value="/profile/"')
        credentials = {"email": self.user.username, "password": self.password}
        self.assertRedirects(self.client.post(reverse("login"), {**credentials, "next": "/profile/"}), "/profile/")
        self.client.logout()
        response = self.client.post(reverse("login"), {**credentials, "next": "//example.test"})
        self.assertRedirects(response, "/dashboard/")

    def test_stale_notification_and_invalid_id(self):
        self.client.force_login(self.user)
        item = Notification.objects.create(
            user=self.user, key="dose:deleted", kind="medicine", title="Reminder", body="Deleted medicine",
            url=reverse("reminder-detail", args=[uuid4()]),
        )
        change = reverse("notification-change")
        response = self.client.post(change, {"action": "open", "id": item.pk}, follow=True)
        self.assertContains(response, "no longer available")
        item.refresh_from_db()
        self.assertTrue(item.read)
        self.assertEqual(self.client.post(change, {"action": "open", "id": "invalid"}).status_code, 404)

    def test_separate_member_and_administrator_sign_in(self):
        admin_login = reverse("admin-login")
        self.assertRedirects(
            self.client.get(reverse("admin-dashboard")),
            admin_login + "?next=/admin-dashboard/",
            fetch_redirect_response=False,
        )
        member_login = self.client.post(admin_login, {"email": self.user.username, "password": self.password})
        self.assertContains(member_login, "Check your username and password.")
        self.assertNotIn("_auth_user_id", self.client.session)
        admin_credentials = {"email": self.admin.email, "password": self.password, "remember": "on"}
        self.assertRedirects(self.client.post(reverse("login"), admin_credentials), admin_login)
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertRedirects(self.client.post(admin_login, admin_credentials), reverse("admin-dashboard"))
        self.assertTrue(self.client.session.get_expire_at_browser_close())

    def test_admin_actions_and_account_permissions(self):
        self.client.force_login(self.user)
        account = reverse("admin-account-status", args=[self.user.pk])
        self.assertEqual(self.client.get(reverse("admin-dashboard")).status_code, 403)
        self.assertEqual(self.client.post(account, {"active": "0"}).status_code, 403)
        self.client.logout()
        self.assertRedirects(self.client.post(reverse("admin-login"), {
            "email": self.admin.email, "password": self.password,
        }), reverse("admin-dashboard"))
        self.assertEqual(self.client.get(account).status_code, 405)
        self.client.post(account, {"active": "0"})
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_active)
        protected = reverse("admin-account-status", args=[self.admin.pk])
        self.assertEqual(self.client.post(protected, {"active": "0"}).status_code, 403)
        ticket = SupportTicket.objects.create(email=self.user.username, subject="Help", message="Test ticket")
        self.client.post(reverse("admin-ticket-status", args=[ticket.pk]), {"resolved": "1"})
        ticket.refresh_from_db()
        self.assertTrue(ticket.resolved)
        self.client.post(reverse("admin-announcement-create"), {"title": "Update", "body": "Test announcement"})
        draft = Announcement.objects.get(title="Update")
        self.assertFalse(draft.published)
        self.client.post(reverse("admin-announcement-publish", args=[draft.pk]))
        draft.refresh_from_db()
        self.assertTrue(draft.published)
        self.assertTrue(AuditLog.objects.filter(actor=self.admin, action__startswith="Published announcement").exists())

