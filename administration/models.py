from django.conf import settings
from django.core.validators import RegexValidator, URLValidator
from django.db import models

from core.models import Record

ANALYTICS_ID_VALIDATOR = RegexValidator(
    r"^(G-[A-Z0-9]{6,15}|UA-\d{4,10}-\d{1,4})?$",
    "Enter a valid Google Analytics Measurement ID (e.g. G-XXXXXXXXXX).",
)
GSC_VERIFICATION_VALIDATOR = RegexValidator(
    r"^[A-Za-z0-9_-]{0,120}$",
    "Enter only the verification token from the Google Search Console HTML tag.",
)


class SupportTicket(Record):
    class Category(models.TextChoices):
        SUPPORT = "support", "Support request"
        CONTACT = "contact", "Contact enquiry"
        COMPLAINT = "complaint", "Complaint"
        FEEDBACK = "feedback", "Feedback"

    class Status(models.TextChoices):
        OPEN = "open", "Open"
        PENDING = "pending", "Pending"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    email = models.EmailField()
    subject = models.CharField(max_length=150)
    message = models.TextField(max_length=2000)
    category = models.CharField(max_length=16, choices=Category.choices, default=Category.SUPPORT)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN)
    resolved = models.BooleanField(default=False)
    is_read = models.BooleanField(default=False)

    class Meta:
        db_table = "support_tickets"
        permissions = [("export_supportticket", "Can export support enquiries")]
        indexes = [
            models.Index(fields=["status", "-created_at"], name="ticket_status_idx"),
            models.Index(fields=["resolved", "-created_at"], name="ticket_resolved_idx"),
            models.Index(fields=["is_read", "-created_at"], name="ticket_read_idx"),
        ]


class TicketReply(Record):
    ticket = models.ForeignKey(SupportTicket, on_delete=models.CASCADE, related_name="replies")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    message = models.TextField(max_length=2000)
    emailed = models.BooleanField(default=False)

    class Meta:
        db_table = "ticket_replies"
        ordering = ["created_at", "pk"]


class AuditLog(Record):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    action = models.CharField(max_length=180)

    class Meta:
        db_table = "audit_logs"
        indexes = [models.Index(fields=["-created_at"], name="audit_created_idx")]


class Announcement(Record):
    title = models.CharField(max_length=160)
    body = models.TextField(max_length=1500)
    published = models.BooleanField(default=False)

    class Meta:
        indexes = [models.Index(fields=["published", "-created_at"], name="announce_pub_idx")]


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
    page = models.CharField(
        max_length=20,
        blank=True,
        choices=[
            (key, key.replace("-", " ").title())
            for key in ("home", "about", "features", "how-it-works", "contact", "faq", "privacy", "terms")
        ],
    )
    image_url = models.URLField(blank=True, validators=[URLValidator(schemes=["https"])])
    image_alt = models.CharField(max_length=150, blank=True)
    image_path = models.CharField(max_length=300, blank=True)
    document_path = models.CharField(max_length=300, blank=True)
    document_name = models.CharField(max_length=150, blank=True)

    def clean(self):
        super().clean()
        from django.core.exceptions import ValidationError

        if self.kind == self.Kind.PAGE and not self.page:
            raise ValidationError({"page": "Choose the page for this section."})
        if (self.image_url or self.image_path) and not self.image_alt:
            raise ValidationError({"image_alt": "Describe the image for screen readers."})

    class Meta:
        indexes = [models.Index(fields=["published", "kind", "position"], name="sitecontent_pub_idx")]
        constraints = [
            models.UniqueConstraint(
                fields=["kind"],
                condition=models.Q(published=True, kind__in=["banner", "contact", "footer"]),
                name="one_published_site_content_per_slot",
            )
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
    analytics_id = models.CharField(max_length=32, blank=True, validators=[ANALYTICS_ID_VALIDATOR])
    google_site_verification = models.CharField(max_length=120, blank=True, validators=[GSC_VERIFICATION_VALIDATOR])
    privacy_text = models.TextField(max_length=12000, blank=True)
    terms_text = models.TextField(max_length=12000, blank=True)
    admin_idle_timeout_minutes = models.PositiveSmallIntegerField(default=30)
    require_admin_2fa = models.BooleanField(default=False)
    maintenance = models.BooleanField(default=False)

    class Meta:
        verbose_name_plural = "Website settings"
        constraints = [models.CheckConstraint(condition=models.Q(id=1), name="single_site_settings")]

    def __str__(self):
        return "Website settings"


class DatabaseBackup(Record):
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    filename = models.CharField(max_length=180)
    engine = models.CharField(max_length=32)
    size_bytes = models.PositiveBigIntegerField(default=0)
    checksum = models.CharField(max_length=64, blank=True)
    record_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=20, default="completed")
    file_path = models.CharField(max_length=400, blank=True)
    notes = models.CharField(max_length=240, blank=True)

    class Meta:
        db_table = "database_backups"
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.filename


class EmailTemplate(Record):
    slug = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    subject = models.CharField(max_length=160)
    body = models.TextField(max_length=4000)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "email_templates"
        ordering = ["name"]

    def __str__(self):
        return self.name


class EmailLog(Record):
    class Status(models.TextChoices):
        SENT = "sent", "Sent"
        FAILED = "failed", "Failed"

    recipient = models.EmailField()
    subject = models.CharField(max_length=200)
    template_slug = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SENT)
    error_detail = models.CharField(max_length=240, blank=True)
    sent_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "email_logs"
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["status", "-created_at"], name="email_log_status_idx")]


class DailyVisit(models.Model):
    day = models.DateField(primary_key=True)
    views = models.PositiveIntegerField(default=0)
    unique_visitors = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "daily_visits"
        ordering = ["-day"]
