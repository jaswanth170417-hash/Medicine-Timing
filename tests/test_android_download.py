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
        self.assertEqual(int(headers["Content-Length"]), 55242547)
        with closing(self.client.get(url)) as response:
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response["Content-Type"], "application/vnd.android.package-archive")
            self.assertIn("attachment", response["Content-Disposition"])
            digest = hashlib.sha256()
            for chunk in response.streaming_content:
                digest.update(chunk)
            self.assertEqual(digest.hexdigest(), "a9931c6577ce137b274da8708479e6efb94f16e5f3b4fdcdd77072569020e8ae")
        self.assertEqual(self.client.post(url).status_code, 405)
