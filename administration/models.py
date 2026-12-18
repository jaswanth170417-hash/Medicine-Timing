from django.conf import settings
from django.core.validators import URLValidator
from django.db import models

from core.models import Record

class SupportTicket(Record):
    email = models.EmailField()
    subject = models.CharField(max_length=150)
    message = models.TextField(max_length=2000)
    resolved = models.BooleanField(default=False)
    is_read = models.BooleanField(default=False)

    class Meta:
        db_table = "support_tickets"
        permissions = [("export_supportticket", "Can export support enquiries")]

class AuditLog(Record):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=180)

    class Meta:
        db_table = "audit_logs"

class Announcement(Record):
    title = models.CharField(max_length=160)
    body = models.TextField(max_length=1500)
    published = models.BooleanField(default=False)

class JobRun(Record):
    job = models.CharField(max_length=60, unique=True)
    last_success = models.DateTimeField(null=True)
    failures = models.PositiveIntegerField(default=0)
    last_error = models.CharField(max_length=120, blank=True)

class SiteContent(Record):
    class Kind(models.TextChoices):
        BANNER = "banner", "Homepage banner"
        FAQ = "faq", "FAQ entry"
        CONTACT = "contact", "Contact information"
        FOOTER = "footer", "Public footer note"
        PAGE = "page", "Public page section"

    kind = models.CharField(max_length=10, choices=Kind.choices)
    title = models.CharField(max_length=150)
    body = models.TextField(max_length=2000)
    published = models.BooleanField(default=False)
    position = models.PositiveSmallIntegerField(default=0)
    page = models.CharField(max_length=20, blank=True, choices=[
        (key, key.replace("-", " ").title())
        for key in ("home", "about", "features", "how-it-works", "contact", "faq", "privacy", "terms")
    ])
    image_url = models.URLField(blank=True, validators=[URLValidator(schemes=["https"])])
    image_alt = models.CharField(max_length=150, blank=True)

    def clean(self):
        super().clean()
        from django.core.exceptions import ValidationError
        if self.kind == self.Kind.PAGE and not self.page:
            raise ValidationError({"page": "Choose the page for this section."})
        if self.image_url and not self.image_alt:
            raise ValidationError({"image_alt": "Describe the image for screen readers."})

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["kind"], condition=models.Q(
                published=True, kind__in=["banner", "contact", "footer"]
            ), name="one_published_site_content_per_slot")
        ]

    def __str__(self):
        return self.title

class SiteSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    name = models.CharField(max_length=64, default="Medicine-Timing")
    contact_email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.TextField(max_length=400, blank=True)
    social_url = models.URLField(blank=True, validators=[URLValidator(schemes=["https"])])
    logo_url = models.URLField(blank=True, validators=[URLValidator(schemes=["https"])])
    favicon_url = models.URLField(blank=True, validators=[URLValidator(schemes=["https"])])
    home_title = models.CharField(max_length=80, blank=True)
    home_description = models.CharField(max_length=220, blank=True)
    maintenance = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = "Website settings"
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name="single_site_settings")]

    def __str__(self):
        return "Website settings"
