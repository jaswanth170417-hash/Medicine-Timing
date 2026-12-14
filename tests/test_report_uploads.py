from io import BytesIO
from reportlab.pdfgen.canvas import Canvas
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from reports.models import UploadedReport

class ReportUploads(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user("uploader", "uploader@example.test", "Test-pass-329!")
        self.other = get_user_model().objects.create_user("other", "other@example.test", "Test-pass-987!")
        self.client.force_login(self.owner)

    def test_upload_download_isolation_and_delete(self):
        output = BytesIO()
        pdf = Canvas(output)
        pdf.drawString(40, 100, "Synthetic test document")
        pdf.save()
        content = output.getvalue()
        response = self.client.post("/reports/", {"action":"upload", "title":"Test lab result", "file":SimpleUploadedFile("lab.pdf",content,"application/pdf")})
        self.assertEqual(response.status_code,302)
        report = UploadedReport.objects.get()
        self.assertNotEqual(bytes(report.content), content)
        path = f"/reports/uploads/{report.pk}/"
        response = self.client.get(path)
        self.assertEqual(response.content,content)
        self.assertEqual(response["Cache-Control"],"private, no-store")
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(path).status_code,404)
        self.assertEqual(self.client.post(path+"delete/").status_code,404)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(path+"delete/").status_code,405)
        self.assertEqual(self.client.post(path+"delete/").status_code,302)
        self.assertFalse(UploadedReport.objects.exists())

    def test_invalid_file_rejected(self):
        for name,content in [("invalid.pdf",b"%PDF-1.4 invalid %%EOF"),("fake.pdf",b"not a pdf"),("script.html",b"<script>alert(1)</script>"),("fake.png",b"bad image"),("big.pdf",b"x"*(5*1024*1024+1))]:
            response=self.client.post("/reports/",{"action":"upload","title":"Invalid", "file":SimpleUploadedFile(name,content)})
            self.assertEqual(response.status_code,200)
            self.assertFalse(UploadedReport.objects.exists())
