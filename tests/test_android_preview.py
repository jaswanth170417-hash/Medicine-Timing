from contextlib import closing
from hashlib import sha256
from django.test import TestCase
from django.urls import reverse


class PreviewDownloadTests(TestCase):
    def test_signed_preview(self):
        url = reverse('android-preview')
        with closing(self.client.get(url)) as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn("Medicine-Timing-1.1.2.apk", response["Content-Disposition"])
            digest = sha256()
            for chunk in response.streaming_content:
                digest.update(chunk)
            self.assertEqual(digest.hexdigest(), '64dee23dcd2a7e061bcab71277c01ad2d2aafeba688e59d3e7191d2352f93de6')
        self.assertEqual(self.client.post(url).status_code, 405)
