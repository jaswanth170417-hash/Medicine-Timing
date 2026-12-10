import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models

from core.models import Record

class User(AbstractUser):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)

    class Meta:
        db_table = "users"

class Profile(Record):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=150)
    mobile = models.CharField(max_length=24)
    photo = models.CharField(max_length=300, blank=True)
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    language = models.CharField(max_length=2, choices=[("en","English"), ("te","Telugu"), ("hi","Hindi")], default="en")
    consent_at = models.DateTimeField()

    class Meta:
        db_table = "user_profiles"

class Preferences(Record):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="preferences")
    theme = models.CharField(max_length=5, choices=[("light","Light"),("dark","Dark")], default="light")
    private_alerts = models.BooleanField(default=True)

    class Meta:
        db_table = "user_settings"
