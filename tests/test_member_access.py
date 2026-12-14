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

    def test_sign_in_choices(self):
        for path in ("/login/", "/admin/sign-in/"):
            response = self.client.get(path)
            self.assertContains(response, ">Member</a>")
            self.assertContains(response, ">Administrator</a>")
            for label in ("Parent", "Child", "Family"):
                self.assertNotContains(response, label)

    def test_personal_logins_still_work(self):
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
