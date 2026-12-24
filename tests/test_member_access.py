from django.test import TestCase
from django.urls import Resolver404, resolve
from accounts.models import User


class MemberAccess(TestCase):
    def test_removed_routes(self):
        for path in ("parent/sign-in", "child/sign-in", "parent/register", "family",
                     "family/enable", "family/children/add",
                     "family/children/12345678-1234-1234-1234-123456789012/password"):
            with self.assertRaises(Resolver404):
                resolve("/" + path + "/")

    def test_admin_sign_in_is_unlisted(self):
        for path in ("/", "/login/", "/register/"):
            self.assertNotContains(self.client.get(path), 'href="/admin/sign-in/"')
        self.assertContains(self.client.get("/admin/sign-in/"), "Administrator sign-in")

    def test_personal_logins_still_work(self):
        owner = None
        for role, identifier in (("parent", "existing@example.org"), ("child", "existing-user")):
            user = User.objects.create_user(identifier, identifier if role == "parent" else "legacy@example.invalid",
                                            "sample-long-password", role=role,
                                            parent=None if role == "parent" else owner)
            if role == "parent":
                owner = user
            response = self.client.post("/login/", {"email": identifier, "password": "sample-long-password"})
            self.assertRedirects(response, "/dashboard/", fetch_redirect_response=False)
            self.assertNotContains(self.client.get("/profile/"), "/family/")
            self.client.logout()
