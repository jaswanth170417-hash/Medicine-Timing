from contextlib import closing
import hashlib

from django.test import TestCase
from django.urls import reverse


class AndroidDownloadTests(TestCase):
    def test_public_download_matches_signed_release(self):
        url = reverse("android-download")
        self.assertContains(self.client.get("/"), f'href="{url}"')
        headers = self.client.head(url)
        self.assertEqual(headers.status_code, 200)
        self.assertEqual(int(headers["Content-Length"]), 55049228)
        with closing(self.client.get(url)) as response:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/vnd.android.package-archive")
            self.assertIn("attachment", response["Content-Disposition"])
            digest = hashlib.sha256()
            for chunk in response.streaming_content:
                digest.update(chunk)
            self.assertEqual(digest.hexdigest(), "24a7f4fce417f1d6adb021fe603c670e7f7fce7110a5533c023aa8cbead3ef07")
        self.assertEqual(self.client.post(url).status_code, 405)
