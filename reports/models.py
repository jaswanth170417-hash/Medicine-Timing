from django.conf import settings
from django.db import models

from core.models import Record

class GeneratedReport(Record):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    path = models.CharField(max_length=300)
    start = models.DateField()
    end = models.DateField()

    class Meta:
        db_table = "generated_reports"
