from zoneinfo import available_timezones

from django import forms
from django.contrib.auth.forms import PasswordResetForm, UserCreationForm
from django.core.validators import RegexValidator

from accounts.models import Profile, User
from core.forms import PhotoField

phone = RegexValidator(r"^\+?[0-9 ()-]{7,24}$", "Enter a valid mobile number.")
TIMEZONE_CHOICES = tuple((z, z) for z in sorted(available_timezones()))

class Registration(UserCreationForm):
    full_name = forms.CharField(max_length=150)
    email = forms.EmailField(max_length=150)
    mobile = forms.CharField(max_length=24, validators=[phone])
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
    mobile = forms.CharField(max_length=24, validators=[phone])
    theme = forms.ChoiceField(choices=[("light","Light"),("dark","Dark")])
    private_alerts = forms.BooleanField(required=False, label="Hide details in email and browser alerts")
    email_alerts = forms.BooleanField(required=False)

    class Meta:
        model = Profile
        fields = ["full_name","email","mobile","upload","timezone","language","theme","private_alerts","email_alerts"]

    def clean_email(self):
        email = self.cleaned_data["email"].lower()
        if email.endswith(".invalid"):
            raise forms.ValidationError("Enter an email address that can receive messages.")
        if User.objects.filter(email__iexact=email).exclude(pk=self.instance.user_id).exists():
            raise forms.ValidationError("This email already has an account.")
        return email


class AccountPasswordResetForm(PasswordResetForm):
    def get_users(self, email):
        return (user for user in super().get_users(email) if user.role != User.Role.CHILD)
