from zoneinfo import available_timezones

from django import forms
from django.contrib.auth.forms import PasswordResetForm, SetPasswordForm, UserCreationForm
from django.core.validators import RegexValidator

from accounts.models import Profile, User
from core.forms import PhotoField

phone = RegexValidator(r"^\+?[0-9 ()-]{7,24}$", "Enter a valid mobile number.")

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
    email = forms.EmailField(max_length=150)
    upload = PhotoField(required=False, label="Profile photograph")
    timezone = forms.ChoiceField(choices=[(z,z) for z in sorted(available_timezones())])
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


class ChildRegistration(SetPasswordForm):
    display_name = forms.CharField(max_length=80, label="Child’s display name")
    permission = forms.BooleanField(label="I am authorized to create and manage this child’s account.")
    field_order = ["display_name", "new_password1", "new_password2", "permission"]


class ChildPasswordReset(SetPasswordForm):
    parent_password = forms.CharField(
        label="Your parent account password",
        widget=forms.PasswordInput(attrs={"autocomplete": "current-password"}),
    )
    field_order = ["parent_password", "new_password1", "new_password2"]

    def __init__(self, child, parent, *args, **kwargs):
        self.parent = parent
        super().__init__(child, *args, **kwargs)

    def clean_parent_password(self):
        password = self.cleaned_data["parent_password"]
        if not self.parent.check_password(password):
            raise forms.ValidationError("Enter your current parent account password.")
        return password
