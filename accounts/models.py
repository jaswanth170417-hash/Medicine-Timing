import uuid

from django.contrib.auth.models import AbstractUser
from django.db import models

from core.models import Record

class User(AbstractUser):
    class Role(models.TextChoices):
        MEMBER = "member", "Member"
        PARENT = "parent", "Parent"
        CHILD = "child", "Child"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True)
    role = models.CharField(max_length=6, choices=Role.choices, default=Role.MEMBER)
    parent = models.ForeignKey("self", on_delete=models.PROTECT, related_name="children", null=True, blank=True)

    class Meta:
        db_table = "users"
        constraints = [
            models.CheckConstraint(
                condition=models.Q(role="child", parent__isnull=False) | (
                    ~models.Q(role="child") & models.Q(parent__isnull=True)
                ),
                name="accounts_child_parent_required",
            ),
        ]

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

class VerifiedContact(Record):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="verified")
    email = models.EmailField(null=True, unique=True)
    mobile = models.CharField(max_length=16, null=True, unique=True)
