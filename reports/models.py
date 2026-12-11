from django.conf import settings
from django.db import models

from core.models import Record

class GeneratedReport(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    path = models.CharField(max_length=300)
    content = models.BinaryField(null=True, blank=True)
    start = models.DateField()
    end = models.DateField()

    class Meta:
        db_table = "generated_reports"


class UploadedReport(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    title = models.CharField(max_length=120)
    filename = models.CharField(max_length=180)
    content_type = models.CharField(max_length=40)
    content = models.BinaryField()
    size = models.PositiveIntegerField()

    class Meta:
        db_table = "uploaded_reports"
