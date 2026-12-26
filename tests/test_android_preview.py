from contextlib import closing
from hashlib import sha256
from django.test import TestCase
from django.urls import reverse


class PreviewDownloadTests(TestCase):
    def test_signed_preview(self):
        url = reverse('android-preview')
        with closing(self.client.get(url)) as response:
            self.assertEqual(response.status_code, 200)
            digest = sha256()
            for chunk in response.streaming_content:
                digest.update(chunk)
            self.assertEqual(digest.hexdigest(), 'f41a8b1c3a4af0c9b8d8c21f2b3df555eb0e30df379b7b855fca594cc3b579b9')
        self.assertEqual(self.client.post(url).status_code, 405)
