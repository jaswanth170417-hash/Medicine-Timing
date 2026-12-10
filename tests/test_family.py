from django.contrib.auth import get_user_model
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from medicines.models import Medicine


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class FamilyAccounts(TestCase):
    parent_password = "Parent-fixture-maple-412!"
    child_password = "Child-fixture-sky-087!"

    def setUp(self):
        self.user_model = get_user_model()
        self.parent = self.user_model.objects.create_user(
            "parent-a@example.test", "parent-a@example.test", self.parent_password, role="parent",
        )

    def create_child(self):
        self.client.force_login(self.parent)
        result = self.client.post(reverse("child-create"), {
            "display_name": "Child A",
            "new_password1": self.child_password,
            "new_password2": self.child_password,
            "permission": "on",
        })
        self.assertRedirects(result, reverse("family"))
        return self.parent.children.get()

    def child_sign_in(self, client, child, password=None):
        return client.post(reverse("child-login"), {
            "username": child.username, "password": password or self.child_password,
        })

    def test_parent_registration_and_sign_in(self):
        self.assertContains(self.client.get(reverse("parent-register")), "Create a parent account")
        result = self.client.post(reverse("parent-register"), {
            "full_name": "New parent", "email": "new-parent@example.test", "mobile": "1234567890",
            "password1": self.parent_password, "password2": self.parent_password, "consent": "on",
        })
        self.assertRedirects(result, reverse("family"))
        self.assertEqual(self.user_model.objects.get(email="new-parent@example.test").role, "parent")
        self.client.logout()
        self.assertRedirects(self.client.post(reverse("parent-login"), {
            "email": self.parent.email, "password": self.parent_password,
        }), reverse("family"))

    def test_enable_parent_access_from_member_profile(self):
        member = self.user_model.objects.create_user("member@example.test", "member@example.test", self.parent_password)
        self.client.force_login(member)
        self.assertEqual(self.client.get(reverse("family")).status_code, 403)
        self.assertEqual(self.client.get(reverse("family-enable")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("family-enable")), reverse("family"))
        member.refresh_from_db()
        self.assertEqual(member.role, "parent")

    def test_child_login_and_record_isolation(self):
        child = self.create_child()
        self.assertContains(self.client.get(reverse("family")), child.username)
        self.assertEqual(child.profile.mobile, "")
        medicine = Medicine.objects.create(
            user=child, name="Private child record", category="Tablet", dosage="Example",
            frequency="Daily", food="none", start=timezone.localdate(),
        )
        path = reverse("medicine-detail", args=[medicine.pk])
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertNotContains(self.client.get(reverse("family")), medicine.name)
        child_client = Client()
        denied = child_client.post(reverse("parent-login"), {"email": child.username, "password": self.child_password})
        self.assertEqual(denied.status_code, 200)
        self.assertNotIn("_auth_user_id", child_client.session)
        self.assertRedirects(self.child_sign_in(child_client, child), reverse("dashboard"))
        self.assertContains(child_client.get(path), medicine.name)
        self.assertEqual(child_client.get(reverse("family")).status_code, 403)
        self.assertNotContains(child_client.get(reverse("profile")), 'name="email_alerts"')
        self.assertEqual(child_client.post(reverse("family-enable")).status_code, 403)

    def test_only_linked_parent_can_reset_child_password(self):
        child = self.create_child()
        child_client = Client()
        self.assertRedirects(self.child_sign_in(child_client, child), reverse("dashboard"))
        route = reverse("child-password", args=[child.pk])
        other = self.user_model.objects.create_user("other@example.test", role="parent")
        other_client = Client()
        other_client.force_login(other)
        self.assertEqual(other_client.get(route).status_code, 404)
        password = "Child-replacement-cloud-811!"
        data = {"parent_password": "wrong-password", "new_password1": password, "new_password2": password}
        self.assertContains(self.client.post(route, data), "Enter your current parent account password.")
        self.assertRedirects(self.client.post(route, {**data, "parent_password": self.parent_password}), reverse("family"))
        self.assertEqual(child_client.get(reverse("dashboard")).status_code, 302)
        self.assertRedirects(self.child_sign_in(child_client, child, password), reverse("dashboard"))

    def test_child_cannot_reset_by_email_and_parent_cannot_orphan_child(self):
        child = self.create_child()
        self.assertRedirects(self.client.post(reverse("account-delete"), {"password": self.parent_password}), reverse("profile"))
        self.assertTrue(self.parent.children.filter(pk=child.pk).exists())
        self.client.logout()
        self.client.post(reverse("password_reset"), {"email": child.email})
        self.assertEqual(len(mail.outbox), 0)
