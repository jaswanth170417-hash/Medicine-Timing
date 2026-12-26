from django.test import TestCase
from django.urls import reverse

from core.views import ANDROID_PREVIEW_URL


class PreviewDownloadTests(TestCase):
    def test_signed_preview(self):
        url = reverse("android-preview")
        response = self.client.get(url)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], ANDROID_PREVIEW_URL)
        self.assertIn("Medicine-Timing-1.2.0.apk", response["Location"])
        self.assertEqual(self.client.post(url).status_code, 405)
