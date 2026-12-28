from zoneinfo import available_timezones

from django import forms
from django.conf import settings
from django.contrib.auth.forms import SetPasswordForm, UserCreationForm
from django.contrib.auth.models import Group, Permission
from django.core.validators import RegexValidator

from accounts.models import User
from administration.models import Announcement, EmailTemplate, SiteContent, SiteSettings, SupportTicket
from core.forms import PhotoField

phone_validator = RegexValidator(r"^\+?[0-9 ()-]{7,24}$", "Enter a valid mobile number.")

MODULE_PERMISSIONS = [
    ("User management", [
        ("accounts.view_user", "View registered users"),
        ("accounts.add_user", "Create member accounts"),
        ("accounts.change_user", "Edit, reset passwords, and enable/disable users"),
    ]),
    ("Support enquiries", [
        ("administration.view_supportticket", "View support enquiries"),
        ("administration.change_supportticket", "Reply, update status, and mark read/unread"),
        ("administration.delete_supportticket", "Delete spam enquiries"),
        ("administration.export_supportticket", "Export enquiry records"),
    ]),
    ("Website content & announcements", [
        ("administration.view_sitecontent", "View website content"),
        ("administration.add_sitecontent", "Create website content and upload media"),
        ("administration.change_sitecontent", "Edit, publish, and replace website content"),
        ("administration.delete_sitecontent", "Delete website content"),
        ("administration.view_announcement", "View announcements"),
        ("administration.add_announcement", "Create announcement drafts"),
        ("administration.change_announcement", "Publish announcements"),
    ]),
    ("Emails, analytics, jobs & audit logs", [
        ("administration.view_emailtemplate", "View email templates"),
        ("administration.change_emailtemplate", "Edit email templates and send test emails"),
        ("administration.view_emaillog", "View email delivery logs"),
        ("administration.view_jobrun", "View analytics, system monitoring, and background jobs"),
        ("administration.view_auditlog", "View security and audit logs"),
    ]),
    ("Website settings", [
        ("administration.view_sitesettings", "View website settings"),
        ("administration.change_sitesettings", "Update website settings, analytics, and maintenance mode"),
    ]),
]


class AnnouncementForm(forms.ModelForm):
    class Meta:
        model = Announcement
        fields = ["title", "body"]
        widgets = {"body": forms.Textarea(attrs={"rows": 4})}


class AccountCreateForm(UserCreationForm):
    full_name = forms.CharField(max_length=150, label="Full name")
    email = forms.EmailField(max_length=150)
    mobile = forms.CharField(max_length=24, required=False, validators=[phone_validator], label="Mobile number")
    is_active = forms.BooleanField(required=False, initial=True, label="Account active")
    send_welcome = forms.BooleanField(required=False, initial=False, label="Send welcome email")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "full_name", "mobile", "is_active")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class AccountDetailForm(forms.Form):
    full_name = forms.CharField(max_length=150, label="Full name")
    mobile = forms.CharField(max_length=24, required=False, validators=[phone_validator], label="Mobile number")
    timezone = forms.ChoiceField(
        required=False,
        choices=[("", "Keep current")] + [(z, z) for z in sorted(available_timezones())],
        label="Time zone",
    )
    language = forms.ChoiceField(
        required=False,
        choices=[("", "Keep current"), ("en", "English"), ("te", "Telugu"), ("hi", "Hindi")],
        label="Language",
    )


class AdminSetPasswordForm(SetPasswordForm):
    pass


class SiteContentForm(forms.ModelForm):
    image_upload = PhotoField(required=False, label="Upload or replace image (JPEG, PNG, WebP)")
    remove_image = forms.BooleanField(required=False, label="Remove uploaded image")
    document_upload = forms.FileField(required=False, label="Upload or replace downloadable file (PDF, TXT, CSV)")
    remove_document = forms.BooleanField(required=False, label="Remove downloadable file")

    class Meta:
        model = SiteContent
        fields = ["kind", "page", "title", "body", "image_url", "image_alt", "position", "published"]
        widgets = {
            "body": forms.Textarea(attrs={"rows": 5}),
            "image_url": forms.URLInput(attrs={"placeholder": "https://example.com/image.png"}),
        }
        help_texts = {
            "page": "Required when kind is Public page section.",
            "image_url": "Optional external HTTPS image URL.",
            "image_alt": "Required if an image URL or upload is provided.",
        }

    def clean(self):
        data = super().clean()
        upload = data.get("image_upload")
        if upload and not data.get("image_alt"):
            self.add_error("image_alt", "Describe the image for screen readers.")
        return data

    def _post_clean(self):
        super()._post_clean()
        if any("one_published_site_content_per_slot" in str(err) for err in self.non_field_errors()):
            self._errors["__all__"] = self.error_class(
                [f"Another {self.instance.get_kind_display()} is already published. Unpublish it first."]
            )


class SiteSettingsForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if settings.ADMIN_MFA_REQUIRED:
            self.initial["require_admin_2fa"] = True
            self.fields["require_admin_2fa"].disabled = True
            self.fields["require_admin_2fa"].help_text = "Mandatory in production."

    admin_idle_timeout_minutes = forms.IntegerField(
        required=False,
        min_value=5,
        max_value=480,
        initial=30,
        label="Admin idle session timeout (minutes)",
    )

    class Meta:
        model = SiteSettings
        fields = [
            "name",
            "logo_url",
            "favicon_url",
            "contact_email",
            "phone",
            "address",
            "social_url",
            "home_title",
            "home_description",
            "analytics_id",
            "google_site_verification",
            "admin_idle_timeout_minutes",
            "require_admin_2fa",
            "privacy_text",
            "terms_text",
            "maintenance",
        ]
        widgets = {
            "address": forms.Textarea(attrs={"rows": 3}),
            "home_description": forms.Textarea(attrs={"rows": 2}),
            "privacy_text": forms.Textarea(attrs={"rows": 4}),
            "terms_text": forms.Textarea(attrs={"rows": 4}),
        }
        labels = {
            "name": "Website name",
            "logo_url": "Logo URL (HTTPS)",
            "favicon_url": "Favicon URL (HTTPS)",
            "contact_email": "Contact email",
            "phone": "Phone number",
            "address": "Address",
            "social_url": "Social media URL (HTTPS)",
            "home_title": "Homepage SEO title",
            "home_description": "Homepage meta description",
            "analytics_id": "Google Analytics ID (optional, e.g. G-XXXXXXXXXX)",
            "google_site_verification": "Google Search Console verification token (content value)",
            "admin_idle_timeout_minutes": "Admin idle session timeout (minutes)",
            "require_admin_2fa": "Require 6-digit email verification code for admin sign-in",
            "privacy_text": "Custom Privacy Policy content (leave blank to use default)",
            "terms_text": "Custom Terms and Conditions content (leave blank to use default)",
            "maintenance": "Enable maintenance mode (public site returns 503)",
        }

    def clean_admin_idle_timeout_minutes(self):
        value = self.cleaned_data.get("admin_idle_timeout_minutes") or 30
        if value < 5 or value > 480:
            raise forms.ValidationError("Choose an idle timeout between 5 and 480 minutes.")
        return value


class StaffCreateForm(UserCreationForm):
    email = forms.EmailField(max_length=150)
    full_name = forms.CharField(max_length=150, required=False, label="Display name")
    groups = forms.ModelMultipleChoiceField(
        queryset=Group.objects.order_by("name"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Assigned roles",
    )
    is_superuser = forms.BooleanField(required=False, label="Super Admin (full system access)")

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "full_name", "groups", "is_superuser")

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email already exists.")
        return email


class StaffEditForm(forms.Form):
    groups = forms.ModelMultipleChoiceField(
        queryset=Group.objects.order_by("name"),
        required=False,
        widget=forms.CheckboxSelectMultiple,
        label="Assigned roles",
    )
    is_active = forms.BooleanField(required=False, label="Account active")
    is_staff = forms.BooleanField(required=False, label="Staff access enabled")
    is_superuser = forms.BooleanField(required=False, label="Super Admin (full system access)")


class RolePermissionForm(forms.Form):
    permissions = forms.MultipleChoiceField(
        required=False,
        widget=forms.CheckboxSelectMultiple,
        choices=[
            (key, f"{group_label}: {label}")
            for group_label, items in MODULE_PERMISSIONS
            for key, label in items
        ],
    )

    def resolve_permissions(self):
        selected = set(self.cleaned_data.get("permissions", []))
        resolved = []
        for key in selected:
            app_label, codename = key.split(".", 1)
            perm = Permission.objects.filter(content_type__app_label=app_label, codename=codename).first()
            if perm:
                resolved.append(perm)
        return resolved


class BackupRestoreForm(forms.Form):
    backup_file = forms.FileField(required=False, label="Upload encrypted backup or legacy JSON file")
    backup_id = forms.UUIDField(required=False, widget=forms.HiddenInput)
    confirmation = forms.CharField(required=False, max_length=64, label="Confirmation phrase")
    password = forms.CharField(required=False, strip=False, widget=forms.PasswordInput, label="Super Admin password")


class TicketReplyForm(forms.Form):
    category = forms.ChoiceField(choices=SupportTicket.Category.choices, label="Category")
    status = forms.ChoiceField(choices=SupportTicket.Status.choices, label="Ticket status")
    message = forms.CharField(
        required=False,
        max_length=2000,
        widget=forms.Textarea(attrs={"rows": 4}),
        label="Admin reply",
    )
    send_email = forms.BooleanField(required=False, initial=True, label="Send reply to user's email address")


class EmailTemplateForm(forms.ModelForm):
    class Meta:
        model = EmailTemplate
        fields = ["name", "subject", "body", "is_active"]
        widgets = {"body": forms.Textarea(attrs={"rows": 6})}

    def clean_subject(self):
        subject = self.cleaned_data["subject"]
        if any(ch in subject for ch in ("\r", "\n")):
            raise forms.ValidationError("Subject cannot contain line breaks.")
        return subject


class TestEmailForm(forms.Form):
    recipient = forms.EmailField(max_length=150, label="Recipient email")
    subject = forms.CharField(max_length=160, initial="Medicine-Timing SMTP test")
    body = forms.CharField(
        max_length=1500,
        widget=forms.Textarea(attrs={"rows": 3}),
        initial="This test message confirms Medicine-Timing email delivery is configured.",
    )

    def clean_subject(self):
        subject = self.cleaned_data["subject"]
        if any(ch in subject for ch in ("\r", "\n")):
            raise forms.ValidationError("Subject cannot contain line breaks.")
        return subject
