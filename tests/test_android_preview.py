from contextlib import closing
from hashlib import sha256
from pathlib import Path
from unittest.mock import Mock, patch

from django.conf import settings
from django.test import TestCase
from django.urls import reverse

from core.views import ANDROID_PREVIEW_FILENAME, ANDROID_PREVIEW_URL


class PreviewDownloadTests(TestCase):
    def test_signed_preview_streams_same_origin(self):
        url = reverse("android-preview")
        local_apk = Path(settings.BASE_DIR) / "downloads" / ANDROID_PREVIEW_FILENAME
        if local_apk.is_file():
            with closing(self.client.get(url)) as response:
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "application/vnd.android.package-archive")
                self.assertIn(ANDROID_PREVIEW_FILENAME, response["Content-Disposition"])
                digest = sha256()
                for chunk in response.streaming_content:
                    digest.update(chunk)
                self.assertEqual(
                    digest.hexdigest(),
                    "81fd1fdd903d722d2be8c4c69cb242ee67d60bcbf1fec5257c2f3d004304da82",
                )
        else:
            fake = Mock()
            fake.status_code = 200
            fake.headers = {"Content-Length": "4", "Accept-Ranges": "bytes"}
            fake.iter_content.return_value = iter([b"PK\x03\x04"])
            with patch("requests.get", return_value=fake) as mock_get:
                with closing(self.client.get(url)) as response:
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response["Content-Type"], "application/vnd.android.package-archive")
                    self.assertEqual(
                        response["Content-Disposition"],
                        f'attachment; filename="{ANDROID_PREVIEW_FILENAME}"',
                    )
                    self.assertEqual(b"".join(response.streaming_content), b"PK\x03\x04")
                    self.assertEqual(mock_get.call_args.args[0], ANDROID_PREVIEW_URL)
        self.assertEqual(self.client.post(url).status_code, 405)

    def test_preview_head_and_fallback(self):
        url = reverse("android-preview")
        local_apk = Path(settings.BASE_DIR) / "downloads" / ANDROID_PREVIEW_FILENAME
        if not local_apk.is_file():
            import requests

            with patch("requests.get", side_effect=requests.Timeout("slow")):
                resp = self.client.get(url)
            self.assertEqual(resp.status_code, 302)
            self.assertEqual(resp["Location"], ANDROID_PREVIEW_URL)
