from contextlib import closing
from hashlib import sha256
from django.test import TestCase
from django.urls import reverse


class PreviewDownloadTests(TestCase):
    def test_signed_preview(self):
        url = reverse('android-preview')
        with closing(self.client.get(url)) as response:
            self.assertEqual(response.status_code, 200)
            self.assertIn("Medicine-Timing-1.1.1.apk", response["Content-Disposition"])
            digest = sha256()
            for chunk in response.streaming_content:
                digest.update(chunk)
            self.assertEqual(digest.hexdigest(), 'a17178d297b5b3cb04c25912bb60895518691df3c47e3aac6a9b2c44672fbb3f')
        self.assertEqual(self.client.post(url).status_code, 405)
