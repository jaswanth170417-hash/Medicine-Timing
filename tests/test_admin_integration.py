import json
import tempfile
from io import BytesIO
from pathlib import Path

from PIL import Image
from django.core import mail
from django.contrib.auth.models import Group
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from openpyxl import load_workbook
from reportlab.pdfgen import canvas

from accounts.models import User
from administration.models import (
    AuditLog,
    DailyVisit,
    DatabaseBackup,
    EmailLog,
    EmailTemplate,
    SiteContent,
    SiteSettings,
    SupportTicket,
    TicketReply,
)


class AdminPanelIntegrationTests(TestCase):
    def setUp(self):
        self.owner_password = "strong-owner-password-99!"
        self.owner = User.objects.create_superuser("owner", "owner@example.test", self.owner_password)
        self.member = User.objects.create_user("member", "member@example.test", "strong-member-password-99!")
        self.support = User.objects.create_user("support", "support@example.test", "strong-support-password-99!", is_staff=True)
        self.support.groups.add(Group.objects.get(name="Support Staff"))
        self.editor = User.objects.create_user("editor_user", "editor@example.test", "strong-editor-password-99!", is_staff=True)
        self.editor.groups.add(Group.objects.get(name="Editor"))

    def test_dashboard_overview_and_audit_table_columns(self):
        SupportTicket.objects.create(email="help@example.test", subject="Unread enquiry", message="Hello")
        self.client.force_login(self.owner)
        response = self.client.get(reverse("admin-dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context["overview_kpis"]), 4)
        self.assertContains(response, "Recent registrations")
        self.assertContains(response, "Operational notifications")
        self.assertContains(response, "Weekly service activity")
        self.assertContains(response, 'id="admin-overview-data"')
        self.assertContains(response, '<th scope="col">Time</th><th scope="col">Actor</th><th scope="col">Action</th>')

        # Subpages should not repeat the overview KPI grid
        audit_page = self.client.get(reverse("admin-audit"))
        self.assertEqual(audit_page.status_code, 200)
        self.assertNotIn("overview_kpis", audit_page.context)
        self.assertContains(audit_page, "Failed admin sign-ins (7d)")

        # Dedicated admin login portal layout
        self.client.logout()
        admin_login = self.client.get(reverse("admin-login"))
        self.assertContains(admin_login, "Admin Portal")
        self.assertContains(admin_login, "Role-based module permissions")
        self.assertNotContains(admin_login, "Create an account")

    def test_content_management_crud_and_slot_protection(self):
        url = reverse("admin-content")
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(url).status_code, 403)
        self.client.force_login(self.support)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(url).status_code, 200)
        resp = self.client.post(url, {
            "kind": "banner",
            "page": "",
            "title": "Service Update",
            "body": "Scheduled maintenance window.",
            "image_url": "",
            "image_alt": "",
            "position": "0",
            "published": "on",
        })
        self.assertEqual(resp.status_code, 302)
        self.assertContains(self.client.get("/"), "Service Update")

        conflict = self.client.post(url, {
            "kind": "banner",
            "page": "",
            "title": "Second Banner",
            "body": "Should fail slot constraint.",
            "image_url": "",
            "image_alt": "",
            "position": "1",
            "published": "on",
        })
        self.assertEqual(conflict.status_code, 400)
        self.assertContains(conflict, "already published", status_code=400)

        entry = SiteContent.objects.get(title="Service Update")
        edit_url = reverse("admin-content-edit", args=[entry.pk])
        self.assertEqual(self.client.post(edit_url, {
            "kind": "banner",
            "page": "",
            "title": "Updated Service Banner",
            "body": "Updated banner body.",
            "image_url": "",
            "image_alt": "",
            "position": "0",
            "published": "on",
        }).status_code, 302)
        entry.refresh_from_db()
        self.assertEqual(entry.title, "Updated Service Banner")

        toggle_url = reverse("admin-content-toggle", args=[entry.pk])
        self.assertEqual(self.client.post(toggle_url, {"published": "0"}).status_code, 302)
        entry.refresh_from_db()
        self.assertFalse(entry.published)

        delete_url = reverse("admin-content-delete", args=[entry.pk])
        self.assertEqual(self.client.post(delete_url, {"confirm": "1"}).status_code, 302)
        self.assertFalse(SiteContent.objects.filter(pk=entry.pk).exists())
        self.assertTrue(AuditLog.objects.filter(actor=self.editor, action__startswith="Deleted website content").exists())

    def test_website_settings_management_and_maintenance(self):
        url = reverse("admin-settings")
        self.client.force_login(self.editor)
        self.assertEqual(self.client.get(url).status_code, 403)

        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).status_code, 200)
        resp = self.client.post(url, {
            "name": "Medicine-Timing",
            "logo_url": "https://example.test/logo.png",
            "favicon_url": "https://example.test/favicon.png",
            "contact_email": "support@example.test",
            "phone": "+1 555 0100",
            "address": "100 Health Way",
            "social_url": "https://example.test/social",
            "home_title": "Smart Medication Care",
            "home_description": "Stay on top of doses.",
            "maintenance": "on",
        })
        self.assertEqual(resp.status_code, 302)
        settings_obj = SiteSettings.objects.get(pk=1)
        self.assertTrue(settings_obj.maintenance)
        self.assertEqual(settings_obj.contact_email, "support@example.test")
        self.assertTrue(AuditLog.objects.filter(actor=self.owner, action__icontains="maintenance enabled").exists())

        self.client.logout()
        self.assertEqual(self.client.get("/").status_code, 503)

    def test_staff_and_role_permissions_management(self):
        staff_url = reverse("admin-staff")
        self.client.force_login(self.support)
        self.assertEqual(self.client.get(staff_url).status_code, 403)

        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(staff_url).status_code, 200)
        editor_group = Group.objects.get(name="Editor")
        create_resp = self.client.post(staff_url, {
            "username": "new_editor",
            "email": "new_editor@example.test",
            "full_name": "New Editor",
            "groups": [editor_group.pk],
            "password1": "StrongStaffPass!2026",
            "password2": "StrongStaffPass!2026",
        })
        self.assertEqual(create_resp.status_code, 302)
        created = User.objects.get(username="new_editor")
        self.assertTrue(created.is_staff)
        self.assertFalse(created.is_superuser)
        self.assertTrue(created.has_perm("administration.change_sitecontent"))
        self.assertEqual(created.profile.full_name, "New Editor")

        edit_staff_url = reverse("admin-staff-edit", args=[created.pk])
        manager_group = Group.objects.get(name="Manager")
        self.assertEqual(self.client.post(edit_staff_url, {
            "groups": [manager_group.pk],
            "is_active": "on",
            "is_staff": "on",
        }).status_code, 302)
        created = User.objects.get(pk=created.pk)
        self.assertTrue(created.has_perm("administration.view_auditlog"))
        self.assertFalse(created.has_perm("administration.change_sitecontent"))

        # Staff can sign in using either username or email address
        self.client.logout()
        self.assertRedirects(
            self.client.post(reverse("admin-login"), {"email": "new_editor@example.test", "password": "StrongStaffPass!2026"}),
            reverse("admin-dashboard"),
        )
        self.client.logout()
        self.assertRedirects(
            self.client.post(reverse("admin-login"), {"email": "new_editor", "password": "StrongStaffPass!2026"}),
            reverse("admin-dashboard"),
        )
        self.client.force_login(self.owner)

        # Self-protection: owner cannot deactivate themselves via staff edit
        self.client.post(reverse("admin-staff-edit", args=[self.owner.pk]), {"groups": []})
        self.owner.refresh_from_db()
        self.assertTrue(self.owner.is_active)
        self.assertTrue(self.owner.is_superuser)

        # Role permission matrix edit
        role_url = reverse("admin-role-edit", args=[Group.objects.get(name="Support Staff").pk])
        self.assertEqual(self.client.get(role_url).status_code, 200)
        self.assertEqual(self.client.post(role_url, {
            "permissions": ["administration.view_supportticket", "administration.change_supportticket", "administration.export_supportticket"],
        }).status_code, 302)
        self.support = User.objects.get(pk=self.support.pk)
        self.assertTrue(self.support.has_perm("administration.export_supportticket"))

    def test_ticket_export_formats_and_audit_filtering_and_logout_log(self):
        SupportTicket.objects.create(email="a@example.test", subject="=cmd", message="Test message")
        self.client.force_login(self.owner)

        xlsx = self.client.get(reverse("admin-ticket-export"), {"format": "xlsx"})
        self.assertEqual(xlsx.status_code, 200)
        with BytesIO(xlsx.content) as buf:
            wb = load_workbook(buf, read_only=True)
            rows = list(wb.active.values)
            self.assertEqual(rows[1][2], "'=cmd")
            wb.close()

        pdf = self.client.get(reverse("admin-ticket-export"), {"format": "pdf"})
        self.assertEqual(pdf.status_code, 200)
        self.assertTrue(pdf.content.startswith(b"%PDF-"))

        self.assertEqual(self.client.get(reverse("admin-ticket-export"), {"format": "xml"}).status_code, 400)

        self.client.post(reverse("logout"))
        self.assertTrue(AuditLog.objects.filter(actor=self.owner, action="Signed out of Medicine-Timing administration").exists())

        self.client.force_login(self.owner)
        audit_resp = self.client.get(reverse("admin-audit"), {"audit_q": "Signed out"})
        self.assertEqual(audit_resp.status_code, 200)
        self.assertContains(audit_resp, "Signed out of Medicine-Timing administration")

        audit_csv = self.client.get(reverse("admin-audit-export"), {"audit_q": "Signed out"})
        self.assertEqual(audit_csv.status_code, 200)
        self.assertContains(audit_csv, "Signed out of Medicine-Timing administration")
        self.client.force_login(self.support)
        self.assertEqual(self.client.get(reverse("admin-audit-export")).status_code, 403)

    def test_database_backup_export_and_guarded_restore(self):
        self.client.force_login(self.support)
        self.assertEqual(self.client.post(reverse("admin-database-backup")).status_code, 403)
        self.assertEqual(self.client.get(reverse("admin-database-export")).status_code, 403)

        self.client.force_login(self.owner)
        with tempfile.TemporaryDirectory() as tmpdir:
            with override_settings(BACKUP_DIR=tmpdir):
                create_resp = self.client.post(reverse("admin-database-backup"))
                self.assertEqual(create_resp.status_code, 302)
                backup = DatabaseBackup.objects.first()
                self.assertIsNotNone(backup)
                self.assertTrue(Path(backup.file_path).is_file())

                dl_resp = self.client.get(reverse("admin-database-backup-download", args=[backup.pk]))
                self.assertEqual(dl_resp.status_code, 200)
                from administration.backup_crypto import decrypt_json
                self.assertNotIn(b'"model"', dl_resp.content)
                parsed = json.loads(decrypt_json(dl_resp.content).decode("utf-8"))
                self.assertTrue(any(obj["model"] == "accounts.user" for obj in parsed))

                export_resp = self.client.get(reverse("admin-database-export"))
                self.assertEqual(export_resp.status_code, 200)
                self.assertTrue(isinstance(json.loads(decrypt_json(export_resp.content).decode("utf-8")), list))

                # Preflight verify
                restore_url = reverse("admin-database-restore")
                verify_resp = self.client.post(restore_url, {"backup_id": str(backup.pk), "mode": "verify"})
                self.assertEqual(verify_resp.status_code, 200)
                self.assertContains(verify_resp, "Preflight check passed")

                # Reject disallowed model in uploaded backup
                bad_payload = json.dumps([{"model": "sessions.session", "pk": "abc", "fields": {}}]).encode("utf-8")
                bad_file = SimpleUploadedFile("bad.json", bad_payload, content_type="application/json")
                bad_resp = self.client.post(restore_url, {"backup_file": bad_file, "mode": "verify"})
                self.assertEqual(bad_resp.status_code, 400)

                # Reject restore without valid password & phrase
                fail_restore = self.client.post(restore_url, {
                    "backup_id": str(backup.pk),
                    "mode": "restore",
                    "confirmation": "WRONG",
                    "password": self.owner_password,
                })
                self.assertEqual(fail_restore.status_code, 400)

                # Valid guarded restore
                ok_restore = self.client.post(restore_url, {
                    "backup_id": str(backup.pk),
                    "mode": "restore",
                    "confirmation": "RESTORE BACKUP",
                    "password": self.owner_password,
                })
                self.assertEqual(ok_restore.status_code, 302)
                self.assertTrue(AuditLog.objects.filter(actor=self.owner, action__startswith="Executed guarded restore").exists())

    def test_user_creation_password_reset_and_activity_view(self):
        self.client.force_login(self.owner)
        create_url = reverse("admin-account-create")
        self.assertEqual(self.client.get(create_url).status_code, 200)
        resp = self.client.post(create_url, {
            "username": "created_member",
            "email": "created_member@example.test",
            "full_name": "Created Member",
            "mobile": "+1 555 0199",
            "is_active": "on",
            "send_welcome": "on",
            "password1": "MemberPass!2026",
            "password2": "MemberPass!2026",
        })
        self.assertEqual(resp.status_code, 302)
        created = User.objects.get(username="created_member")
        self.assertFalse(created.is_staff)
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(EmailLog.objects.filter(recipient="created_member@example.test", status="sent").exists())

        detail = reverse("admin-account-detail", args=[created.pk])
        detail_page = self.client.get(detail)
        self.assertContains(detail_page, "Medicines / Schedules")

        # Set password directly
        pw_resp = self.client.post(detail, {
            "action": "set_password",
            "new_password1": "NewMemberPass!2026",
            "new_password2": "NewMemberPass!2026",
        })
        self.assertEqual(pw_resp.status_code, 302)
        created.refresh_from_db()
        self.assertTrue(created.check_password("NewMemberPass!2026"))

        # Send reset email
        reset_resp = self.client.post(detail, {"action": "send_reset_email"})
        self.assertEqual(reset_resp.status_code, 302)
        self.assertEqual(len(mail.outbox), 2)

    def test_content_image_and_document_upload_replace_and_serve(self):
        self.client.force_login(self.editor)
        img_buf = BytesIO()
        Image.new("RGB", (24, 24), color=(23, 105, 170)).save(img_buf, format="PNG")
        img_file = SimpleUploadedFile("banner.png", img_buf.getvalue(), content_type="image/png")
        doc_buf = BytesIO()
        pdf = canvas.Canvas(doc_buf)
        pdf.drawString(72, 720, "Medicine-Timing Care Guide")
        pdf.save()
        doc_bytes = doc_buf.getvalue()
        doc_file = SimpleUploadedFile("guide.pdf", doc_bytes, content_type="application/pdf")

        with tempfile.TemporaryDirectory() as media_dir:
            with override_settings(MEDIA_ROOT=media_dir, PRIVATE_MEDIA_ROOT=media_dir, SUPABASE_URL=""):
                resp = self.client.post(reverse("admin-content"), {
                    "kind": "page",
                    "page": "about",
                    "title": "Care Guide",
                    "body": "Download our guide.",
                    "image_alt": "Care guide icon",
                    "image_upload": img_file,
                    "document_upload": doc_file,
                    "position": "0",
                    "published": "on",
                })
                self.assertEqual(resp.status_code, 302)
                entry = SiteContent.objects.get(title="Care Guide")
                self.assertTrue(entry.image_path)
                self.assertTrue(entry.document_path)

                self.client.logout()
                img_resp = self.client.get(reverse("site-media-image", args=[entry.pk]))
                self.assertEqual(img_resp.status_code, 200)
                self.assertEqual(img_resp.headers.get("X-Content-Type-Options"), "nosniff")
                b"".join(img_resp.streaming_content)
                img_resp.close()
                doc_resp = self.client.get(reverse("site-media-document", args=[entry.pk]))
                self.assertEqual(doc_resp.status_code, 200)
                self.assertEqual(doc_resp.headers.get("X-Content-Type-Options"), "nosniff")
                self.assertEqual(b"".join(doc_resp.streaming_content), doc_bytes)
                doc_resp.close()

    def test_email_management_support_replies_monitoring_and_records_explorer(self):
        self.client.force_login(self.owner)
        # Email management
        emails_url = reverse("admin-emails")
        self.assertEqual(self.client.get(emails_url).status_code, 200)
        self.assertEqual(self.client.post(emails_url, {
            "recipient": "check@example.test",
            "subject": "SMTP probe",
            "body": "Test body",
        }).status_code, 302)
        self.assertTrue(EmailLog.objects.filter(recipient="check@example.test", status="sent").exists())

        tpl = EmailTemplate.objects.get(slug="welcome")
        self.assertEqual(self.client.post(reverse("admin-email-template-edit", args=[tpl.pk]), {
            "name": tpl.name,
            "subject": "Updated Welcome",
            "body": tpl.body,
            "is_active": "on",
        }).status_code, 302)
        tpl.refresh_from_db()
        self.assertEqual(tpl.subject, "Updated Welcome")

        # Support ticket reply & status
        ticket = SupportTicket.objects.create(email="patient@example.test", subject="Need help", message="Question")
        ticket_url = reverse("admin-ticket-detail", args=[ticket.pk])
        self.assertEqual(self.client.post(ticket_url, {
            "category": "complaint",
            "status": "pending",
            "message": "We are reviewing your request.",
            "send_email": "on",
        }).status_code, 302)
        ticket.refresh_from_db()
        self.assertEqual(ticket.category, "complaint")
        self.assertEqual(ticket.status, "pending")
        self.assertEqual(TicketReply.objects.filter(ticket=ticket).count(), 1)

        # Monitoring, yearly analytics, visitor tracking, and DB record explorer
        self.assertEqual(self.client.get(reverse("admin-monitoring")).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertGreaterEqual(DailyVisit.objects.count(), 1)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(reverse("admin-analytics"), {"period": "yearly"}).status_code, 200)
        self.assertEqual(self.client.get(reverse("admin-database-records-export"), {"model": "tickets", "format": "xlsx"}).status_code, 200)

    def test_admin_2fa_and_all_five_roles_exist(self):
        for role_name in ("Admin", "Content Manager", "Support Manager", "Analyst", "Editor", "Manager", "Support Staff"):
            self.assertTrue(Group.objects.filter(name=role_name).exists())

        SiteSettings.objects.create(name="Medicine-Timing", require_admin_2fa=True, analytics_id="G-TEST123456")
        self.client.logout()
        self.assertContains(self.client.get("/"), "G-TEST123456")

        resp = self.client.post(reverse("admin-login"), {"email": "owner", "password": self.owner_password})
        self.assertRedirects(resp, reverse("admin-verify-2fa"))
        self.assertNotIn("_auth_user_id", self.client.session)
        code = mail.outbox[-1].body.split(": ")[1].splitlines()[0].strip()
        verify_resp = self.client.post(reverse("admin-verify-2fa"), {"code": code})
        self.assertRedirects(verify_resp, reverse("admin-dashboard"))
        self.assertIn("_auth_user_id", self.client.session)

    def test_seo_robots_sitemap_structured_data_and_verification(self):
        self.client.logout()
        robots = self.client.get("/robots.txt")
        self.assertEqual(robots.status_code, 200)
        self.assertContains(robots, "Sitemap: http://testserver/sitemap.xml")
        self.assertContains(robots, "Disallow: /admin-dashboard/")

        sitemap = self.client.get("/sitemap.xml")
        self.assertEqual(sitemap.status_code, 200)
        self.assertContains(sitemap, "<loc>http://testserver/</loc>")
        self.assertContains(sitemap, "<loc>http://testserver/features/</loc>")
        self.assertNotContains(sitemap, "/login/")

        home = self.client.get("/")
        self.assertContains(home, '<meta name="robots" content="index, follow">')
        self.assertContains(home, 'type="application/ld+json"')
        self.assertContains(home, '"@type": "WebSite"')

        login_page = self.client.get("/login/")
        self.assertContains(login_page, '<meta name="robots" content="noindex, follow">')

        SiteSettings.objects.create(name="Medicine-Timing", google_site_verification="test-gsc-token")
        self.assertContains(self.client.get("/"), '<meta name="google-site-verification" content="test-gsc-token">')
