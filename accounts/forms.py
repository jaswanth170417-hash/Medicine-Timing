import logging
from zoneinfo import available_timezones

from django import forms
from django.contrib.auth.forms import PasswordResetForm, UserCreationForm
import phonenumbers
from django.template.loader import render_to_string

from accounts.models import Profile, User
from administration.services import send_logged_email
from core.email_backend import BrevoEmailBackend, brevo_enabled, reset_sender_is_test_only
from core.forms import PhotoField

logger = logging.getLogger(__name__)

class MobileNumber(forms.CharField):
    def to_python(self, value):
        text = super().to_python(value)
        if not text:
            return text
        try:
            number = phonenumbers.parse(text, "IN")
            if not number.extension and phonenumbers.is_valid_number(number):
                return phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164)
        except phonenumbers.NumberParseException:
            pass
        raise forms.ValidationError("Enter a valid mobile number with its country code.")


TIMEZONE_CHOICES = tuple((z, z) for z in sorted(available_timezones()))

class Registration(UserCreationForm):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=150)
    mobile = MobileNumber(max_length=24)
    consent = forms.BooleanField(label="I agree to the Privacy Policy and Terms")

    class Meta:
        model = User
        fields = ["full_name", "email", "mobile"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if email.endswith(".invalid"):
            raise forms.ValidationError("Enter an email address that can receive messages.")
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("This email already has an account.")
        return email

class ProfileForm(forms.ModelForm):
    current_password = forms.CharField(required=False, strip=False,
        label="Current password (required to change email or mobile)",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}))

    def clean(self):
        data = super().clean()
        user = self.instance.user
        changed = (data.get("email", user.email) != user.email or
                   data.get("mobile", self.instance.mobile) != self.instance.mobile)
        if changed and not user.check_password(data.get("current_password", "")):
            self.add_error("current_password", "Enter your current password to change contact details.")
        return data

    email = forms.EmailField(max_length=150)
    upload = PhotoField(required=False, label="Profile photograph")
    timezone = forms.ChoiceField(choices=TIMEZONE_CHOICES)
    mobile = MobileNumber(max_length=24)
    theme = forms.ChoiceField(choices=[("light","Light"),("dark","Dark")])
    private_alerts = forms.BooleanField(required=False, label="Hide details in email and browser alerts")
    email_alerts = forms.BooleanField(required=False)
    sms_alerts = forms.BooleanField(
        required=False,
        label="I consent to receive SMS medicine and appointment reminders",
    )
    whatsapp_alerts = forms.BooleanField(
        required=False,
        label="I consent to receive WhatsApp medicine and appointment reminders",
    )

    class Meta:
        model = Profile
        fields = [
            "full_name","email","mobile","upload","timezone","language","theme",
            "private_alerts","email_alerts","sms_alerts","whatsapp_alerts",
        ]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if email.endswith(".invalid"):
            raise forms.ValidationError("Enter an email address that can receive messages.")
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.user_id).exists():
            raise forms.ValidationError("This email already has an account.")
        return email


class AccountPasswordResetForm(PasswordResetForm):
    def __init__(self, *args, sent_by=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.sent_by = sent_by
        self.sent_count = 0
        self.fields["email"].help_text = (
            "Email delivery is in test mode. Only the designated test mailbox can receive reset links."
            if reset_sender_is_test_only()
            else "Use the email address registered to your Medicine-Timing account."
        )

    def get_users(self, email):
        eligible = [user for user in super().get_users(email) if user.role != User.Role.CHILD]
        if not eligible:
            logger.info("Password reset skipped because no eligible account matched.")
        return eligible

    def send_mail(self, subject_template_name, email_template_name, context,
                  from_email, to_email, html_email_template_name=None):
        # Django builds the single-use token. Keep the token and body out of delivery logs.
        subject = "".join(render_to_string(subject_template_name, context).splitlines())
        body = render_to_string(email_template_name, context)
        html = render_to_string(html_email_template_name, context) if html_email_template_name else None
        if send_logged_email(
            to_email, subject, body, template_slug="password_reset", sent_by=self.sent_by,
            from_email=from_email, html_message=html, fail_silently=True,
            connection=BrevoEmailBackend() if brevo_enabled() else None,
        ):
            self.sent_count += 1
            logger.info("Password reset email accepted by the email backend.")
        else:
            logger.warning("Password reset email failed. Check the email delivery log.")
