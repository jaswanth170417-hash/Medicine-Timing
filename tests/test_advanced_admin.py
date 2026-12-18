from io import BytesIO

from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from openpyxl import load_workbook

from accounts.models import User
from administration.models import AuditLog, SiteContent, SiteSettings, SupportTicket


class AdvancedAdminTests(TestCase):
    def setUp(self):
        self.owner = User.objects.create_superuser("owner", "owner@example.test", "strong-owner-password")
        self.member = User.objects.create_user("member", "member@example.test", "strong-member-password")
        self.support = User.objects.create_user("support", "support@example.test", is_staff=True)
        self.support.groups.add(Group.objects.get(name="Support Staff"))

    def test_member_and_support_permissions(self):
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("admin-analytics")).status_code, 403)
        self.client.force_login(self.support)
        self.assertEqual(self.client.get(reverse("admin-support")).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin-ticket-export")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin:auth_group_changelist")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin-database")).status_code, 403)

    def test_superuser_can_create_staff_with_an_existing_role(self):
        self.client.force_login(self.owner)
        editor = Group.objects.get(name="Editor")
        response = self.client.post(reverse("admin:accounts_user_add"), {
            "username":"editor", "email":"editor@example.test", "is_staff":"on",
            "groups":[editor.pk], "password1":"strong-editor-pass-736!",
            "password2":"strong-editor-pass-736!", "_save":"Save",
        })
        self.assertEqual(response.status_code, 302)
        staff = User.objects.get(username="editor")
        self.assertTrue(staff.is_staff)
        self.assertFalse(staff.is_superuser)
        self.assertTrue(staff.has_perm("administration.change_sitecontent"))
        self.assertFalse(staff.has_perm("accounts.change_user"))
        self.assertTrue(staff.check_password("strong-editor-pass-736!"))

    def test_member_profile_edit_and_confirmed_deletion(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("admin:accounts_user_add")).status_code, 200)
        detail = reverse("admin-account-detail", args=[self.member.pk])
        self.assertEqual(self.client.post(detail, {"full_name":"Updated name","is_staff":"1"}).status_code, 302)
        self.assertEqual(self.member.profile.full_name, "Updated name")
        self.member.refresh_from_db()
        self.assertFalse(self.member.is_staff)
        delete = reverse("admin-account-delete", args=[self.member.pk])
        self.assertEqual(self.client.get(delete).status_code, 405)
        self.client.post(delete, {"confirmation":"wrong"})
        self.assertTrue(User.objects.filter(pk=self.member.pk).exists())
        self.client.post(delete, {"confirmation":self.member.username})
        self.assertFalse(User.objects.filter(pk=self.member.pk).exists())
        self.assertTrue(AuditLog.objects.filter(action__startswith="Deleted member account").exists())
        self.assertEqual(self.client.post(reverse("admin-account-delete", args=[self.owner.pk]),
                                          {"confirmation":self.owner.username}).status_code, 403)

    def test_ticket_filters_actions_and_safe_export(self):
        ticket = SupportTicket.objects.create(email="person@example.test", subject="=1+1", message="Example")
        other = SupportTicket.objects.create(email="other@example.test", subject="Other ticket", message="Example")
        action = reverse("admin-ticket-action", args=[ticket.pk])
        self.client.force_login(self.support)
        self.assertEqual(self.client.post(action, {"action":"read"}).status_code, 302)
        ticket.refresh_from_db()
        self.assertTrue(ticket.is_read)
        self.assertEqual(self.client.post(action, {"action":"delete","confirm":"1"}).status_code, 403)
        self.client.force_login(self.owner)
        csv_file = self.client.get(reverse("admin-ticket-export"), {"ticket_q":"person@"})
        self.assertContains(csv_file, "'=1+1")
        self.assertNotContains(csv_file, other.email)
        self.client.post(action, {"action":"delete","confirm":"1"})
        self.assertFalse(SupportTicket.objects.filter(pk=ticket.pk).exists())

    def test_analytics_formats_use_real_counts(self):
        self.client.force_login(self.owner)
        url = reverse("admin-analytics")
        page = self.client.get(url, {"period":"daily"})
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.context["rows"][0][1], 3)
        csv_file = self.client.get(url, {"period":"daily","format":"csv"})
        self.assertContains(csv_file, "Registrations")
        excel = self.client.get(url, {"period":"daily","format":"xlsx"})
        with BytesIO(excel.content) as data:
            book = load_workbook(data, read_only=True)
            self.assertEqual(list(book.active.values)[1][1], 3)
            book.close()
        self.assertTrue(self.client.get(url, {"format":"pdf"}).content.startswith(b"%PDF-"))
        self.assertContains(self.client.get(reverse("admin-database")), "Available")

    def test_content_and_maintenance(self):
        SiteContent.objects.create(kind="faq", title="New FAQ", body="<b>escaped example</b>", published=True)
        SiteContent.objects.create(kind="faq", title="Private draft", body="Example", published=False)
        settings = SiteSettings.objects.create(name="Medicine-Timing", home_title="Scheduling")
        page = self.client.get(reverse("faq"))
        self.assertContains(page, "New FAQ")
        self.assertContains(page, "&lt;b&gt;escaped example&lt;/b&gt;")
        self.assertNotContains(page, "Private draft")
        self.assertContains(self.client.get("/"), "Scheduling | Medicine-Timing")
        settings.maintenance = True
        settings.save(update_fields=["maintenance"])
        response = self.client.get("/")
        self.assertContains(response, "Down for maintenance", status_code=503)
        self.assertTemplateUsed(response, "public/maintenance.html")
        verification = self.client.get(reverse("google-site-verification"))
        self.assertEqual(verification.status_code, 200)
        self.assertEqual(b"".join(verification.streaming_content).strip(),
                         b"google-site-verification: googlee60c54774c664e44.html")
        self.assertEqual(response["Retry-After"], "300")
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertEqual(self.client.get("/api/v1/profile/")["Content-Type"], "text/plain; charset=utf-8")
        self.assertEqual(self.client.get(reverse("admin-login")).status_code, 200)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("admin-dashboard")).status_code, 200)
        self.assertEqual(self.client.get("/").status_code, 200)
