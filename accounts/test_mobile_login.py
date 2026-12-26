from django.contrib.auth import get_user_model
from django.test import Client, TestCase


class MobileWebsiteLoginTests(TestCase):
    def test_mobile_registration_then_independent_browser_login(self):
        email = "Mobile.Test@example.com"
        password = "Example+7&Case!X9"
        result = self.client.post("/api/v1/auth/register/", {
            "email": email, "password": password, "full_name": "Mobile Test",
            "mobile": "+919999999999", "consent": True,
        }, content_type="application/json")
        self.assertEqual(result.status_code, 201, result.content)
        member = get_user_model().objects.get(email=email.lower())
        self.assertTrue(member.check_password(password))
        browser = Client()
        browser.post("/login/", {"email": email, "password": password.lower()})
        self.assertNotIn("_auth_user_id", browser.session)
        response = browser.post("/login/", {"email": email, "password": password})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(browser.session["_auth_user_id"], str(member.pk))
