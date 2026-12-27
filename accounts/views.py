import re
import json
import secrets
from urllib.parse import urlsplit

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import constant_time_compare
from django.core.validators import validate_email
from django.core.exceptions import ValidationError
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from accounts.forms import ProfileForm, Registration
from accounts.models import Preferences, Profile, User
import unicodedata

from core.security import login_limited, login_succeeded, over_limit
from accounts.admin_security import (admin_mfa_required, otp_digest, VERIFIED_SESSION,
                                     PENDING_SESSION, CHALLENGE_TTL)
from accounts.signup import verify_signup
from core.forms import store_photo
from core.storage import remove, serve
from notifications.models import ChannelPreference



@require_http_methods(["GET", "POST", "HEAD"])
def sign_in(request, *, portal=User.Role.MEMBER):
    destination = request.POST.get("next", "") if request.method == "POST" else request.GET.get("next", "")
    login_paths = {reverse(name) for name in ("login", "admin-login", "django-admin-login", "admin-verify-2fa")}
    if (not url_has_allowed_host_and_scheme(destination, {request.get_host()}, require_https=request.is_secure())
            or urlsplit(destination).path in login_paths):
        destination = ""
    if request.user.is_authenticated:
        if portal == "admin" and not request.user.is_staff:
            messages.info(request, "Sign out of your current account before using an administrator account.")
            return redirect("dashboard")
        return sign_in_destination(request.user, destination)

    identifier = ""
    if request.method == "POST":
        identifier = unicodedata.normalize("NFKC", request.POST.get("email", request.POST.get("username", ""))).strip().lower()
        if login_limited(request, identifier):
            response = render(request, "public/error.html", {
                "code": 429, "title": "Too many login attempts. Try again shortly."
            }, status=429)
            response["Retry-After"] = "300"
            return response

        user = authenticate(request, username=identifier, password=request.POST.get("password", ""))
        if user and portal == User.Role.MEMBER and user.is_staff:
            return redirect("admin-login")
        allowed = user and (user.is_staff if portal == "admin" else not user.is_staff)
        if allowed:
            if portal == "admin":
                from administration.content import site_settings
                from administration.models import AuditLog

                if admin_mfa_required(site_settings(request)):
                    # Account-level issuance limits remain in force even after a valid password.
                    if over_limit("admin-otp-send", user.pk, 3, 600):
                        response = render(request, "public/error.html", {
                            "code": 429, "title": "Too many verification requests. Try again later."
                        }, status=429)
                        response["Retry-After"] = "600"
                        return response
                    try:
                        validate_email(user.email)
                    except ValidationError:
                        messages.error(request, "Administrator verification is unavailable. Contact the service owner.")
                        return render(request, "accounts/login.html",
                                      {"next": destination, "portal": portal, "identifier": identifier}, status=403)
                    from administration.services import send_logged_email

                    previous = request.session.pop(PENDING_SESSION, None)
                    if previous:
                        cache.delete(f"admin2fa:{previous}")
                    request.session.cycle_key()
                    code = f"{secrets.randbelow(1_000_000):06d}"
                    token = secrets.token_urlsafe(24)
                    payload = {
                        "user_id": str(user.pk), "backend": user.backend,
                        "identifier": identifier, "destination": destination,
                        "code_hash": otp_digest(token, code),
                        "auth_hash": user.get_session_auth_hash(),
                        "email": user.email,
                    }
                    cache.set(f"admin2fa:{token}", payload, timeout=CHALLENGE_TTL)
                    sent = send_logged_email(
                        user.email,
                        "Medicine-Timing administrator verification code",
                        f"Your 6-digit administrator sign-in verification code is: {code}\n\nThis code expires in 5 minutes.",
                        template_slug="admin_2fa",
                        sent_by=user,
                        fail_silently=True,
                    )
                    if not sent:
                        cache.delete(f"admin2fa:{token}")
                        messages.error(request, "Verification email could not be sent. Try again later.")
                        return render(request, "accounts/login.html",
                                      {"next": destination, "portal": portal, "identifier": identifier}, status=503)
                    request.session[PENDING_SESSION] = token
                    return redirect("admin-verify-2fa")
                login(request, user)
                request.session.pop(VERIFIED_SESSION, None)
                AuditLog.objects.create(actor=user, action="Signed in to Medicine-Timing administration")
            else:
                login(request, user)
            login_succeeded(identifier)
            remember = portal == User.Role.MEMBER and request.POST.get("remember")
            request.session.set_expiry(60 * 60 * 24 * 30 if remember else 0)
            return sign_in_destination(user, destination)
        if portal == "admin":
            from administration.models import AuditLog
            AuditLog.objects.create(action="Failed administrator sign-in")
        messages.error(request, "Check your username and password." if portal == "admin"
                       else "Check your email address and password.")

    return render(request, "accounts/login.html", {"next": destination, "portal": portal, "identifier": identifier})


def sign_in_destination(user, destination):
    if destination:
        return redirect(destination)
    if user.is_staff:
        return redirect("admin-dashboard")
    return redirect("dashboard")


@require_http_methods(["GET", "POST"])
def admin_verify_2fa(request):
    if request.user.is_authenticated:
        return sign_in_destination(request.user, "")
    token = request.session.get(PENDING_SESSION)
    key = f"admin2fa:{token}"
    payload = cache.get(key) if token else None
    if not payload:
        request.session.pop(PENDING_SESSION, None)
        messages.error(request, "Verification session expired. Sign in again.")
        return redirect("admin-login")
    if request.method == "POST":
        # Atomic shared-cache counter: concurrent guesses cannot reset attempts.
        if over_limit("admin-otp-attempts", token, 5, CHALLENGE_TTL):
            cache.delete(key)
            request.session.pop(PENDING_SESSION, None)
            messages.error(request, "Too many verification attempts. Sign in again.")
            return redirect("admin-login")
        code = request.POST.get("code", "").strip()
        if re.fullmatch(r"[0-9]{6}", code) and constant_time_compare(otp_digest(token, code), payload["code_hash"]):
            # A single worker can consume a successful challenge.
            if not cache.add(f"admin2fa-used:{token}", True, timeout=CHALLENGE_TTL):
                return redirect("admin-login")
            cache.delete(key)
            request.session.pop(PENDING_SESSION, None)
            user = User.objects.filter(pk=payload["user_id"], is_active=True, is_staff=True).first()
            if (not user or user.email != payload["email"] or
                    not constant_time_compare(user.get_session_auth_hash(), payload["auth_hash"])):
                return redirect("admin-login")
            login(request, user, backend=payload["backend"])
            request.session[VERIFIED_SESSION] = str(user.pk)
            request.session.set_expiry(0)
            login_succeeded(payload["identifier"])
            from administration.models import AuditLog

            AuditLog.objects.create(actor=user, action="Signed in to Medicine-Timing administration (2FA verified)")
            return sign_in_destination(user, payload.get("destination", ""))
        # Do not write the challenge back or extend its original expiry.
        messages.error(request, "Invalid verification code.")
    return render(request, "accounts/admin_2fa.html")


def register(request):
    if request.user.is_authenticated:
        return sign_in_destination(request.user, "")
    form = Registration(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        if not verify_signup(request, request.POST.get("cf-turnstile-response")):
            form.add_error(None, "Complete the security check and try again.")
        else:
            return _register_valid(request, form)
    return _registration_page(request, form)


def _register_valid(request, form):
    try:
        with transaction.atomic():
            user = create_account(form)
    except IntegrityError:
        form.add_error("email", "This email already has an account.")
    else:
        login(request, user, backend="accounts.backends.CareBackend")
        request.session.set_expiry(0)
        return sign_in_destination(user, "")
    return _registration_page(request, form)


def _registration_page(request, form):
    from django.conf import settings
    return render(request, "components/form.html", {
        "form": form, "title": "Create account", "registration": True,
        "signup_protected": settings.SIGNUP_BOT_PROTECTION,
        "turnstile_site_key": settings.TURNSTILE_SITE_KEY,
    })


@login_required
def profile(request):
    user = request.user
    if request.method == "POST":
        with transaction.atomic():
            user = get_object_or_404(User.objects.select_for_update(), pk=user.pk, is_active=True)
            profile = getattr(user, "profile", None) or Profile.objects.get_or_create(
                user=user, defaults={"full_name": user.get_full_name() or user.username, "consent_at": timezone.now()}
            )[0]
            prefs = getattr(user, "preferences", None) or Preferences.objects.get_or_create(user=user)[0]
            channels = getattr(user, "channels", None) or ChannelPreference.objects.get_or_create(user=user)[0]
            initial = {
                "email": user.email,
                "theme": prefs.theme,
                "private_alerts": prefs.private_alerts,
                "email_alerts": channels.email,
                "sms_alerts": channels.sms,
                "whatsapp_alerts": channels.whatsapp,
            }
            form = ProfileForm(request.POST, request.FILES, instance=profile, initial=initial)
            if user.role == User.Role.CHILD:
                for field in ("email", "mobile", "email_alerts", "sms_alerts", "whatsapp_alerts"):
                    del form.fields[field]
            if form.is_valid():
                try:
                    save_profile(user, form, prefs, channels)
                except IntegrityError:
                    form.add_error(None, "The contact details could not be saved.")
                else:
                    messages.success(request, "Settings saved.")
                    return redirect("profile")
        return render(request, "accounts/profile.html", {"form": form, "profile": profile})

    profile = getattr(user, "profile", None) or Profile.objects.get_or_create(
        user=user, defaults={"full_name": user.get_full_name() or user.username, "consent_at": timezone.now()}
    )[0]
    prefs = getattr(user, "preferences", None) or Preferences.objects.get_or_create(user=user)[0]
    channels = getattr(user, "channels", None) or ChannelPreference.objects.get_or_create(user=user)[0]
    initial = {
        "email": user.email,
        "theme": prefs.theme,
        "private_alerts": prefs.private_alerts,
        "email_alerts": channels.email,
        "sms_alerts": channels.sms,
        "whatsapp_alerts": channels.whatsapp,
    }
    form = ProfileForm(None, instance=profile, initial=initial)
    if user.role == User.Role.CHILD:
        for field in ("email", "mobile", "email_alerts", "sms_alerts", "whatsapp_alerts"):
            del form.fields[field]
    return render(request, "accounts/profile.html", {"form": form, "profile": profile})

@login_required
def photo(request):
    path = getattr(getattr(request.user, "profile", None), "photo", "")
    if not path:
        raise Http404
    return serve("profile-photographs", path)

@login_required
def export(request):
    user = request.user
    from django.apps import apps
    from django.core.serializers.json import DjangoJSONEncoder

    account = {"role": "admin" if user.is_staff else "member", "created": user.date_joined}
    if user.role == User.Role.CHILD:
        account["username"] = user.username
    else:
        account["email"] = user.email
    data = {"account": account}
    relations = {
        "accounts.VerifiedContact":"user", "accounts.Profile":"user", "accounts.Preferences":"user", "medicines.Medicine":"user",
        "medicines.Schedule":"medicine__user", "reminders.Reminder":"medicine__user",
        "reminders.MedicationLog":"reminder__medicine__user", "appointments.Doctor":"user",
        "appointments.Appointment":"user", "appointments.AppointmentReminder":"appointment__user",
        "inventory.Inventory":"medicine__user", "inventory.Refill":"inventory__medicine__user",
        "notifications.Notification":"user", "notifications.ChannelPreference":"user",
        "notifications.MessageLog":"user",
        "reports.GeneratedReport":"user",
    }
    for model, owner in relations.items():
        qs = apps.get_model(model).objects.filter(**{owner:user})
        if model == "reports.GeneratedReport":
            data[model] = list(qs.values("id", "created_at", "updated_at", "path", "start", "end"))
        else:
            data[model] = list(qs.values())
    response = HttpResponse(json.dumps(data, cls=DjangoJSONEncoder, ensure_ascii=False), content_type="application/json")
    response["Content-Disposition"] = 'attachment; filename="medtime-data.json"'
    return response

@login_required
@require_POST
@transaction.atomic
def delete(request):
    user = User.objects.select_for_update().get(pk=request.user.pk)
    if not user.check_password(request.POST.get("password", "")):
        messages.error(request, "Enter your current password to delete your account.")
        return redirect("profile")
    if user.children.exists():
        messages.error(request, "This account has a legacy link. Contact support before deleting it.")
        return redirect("profile")
    logout(request)
    delete_account_records(user)
    return redirect("home")


def delete_account_records(user):
    """Delete an account and remove private storage objects after its transaction commits."""
    from medicines.models import Medicine
    from reports.models import GeneratedReport
    paths = {
        "profile-photographs": [getattr(getattr(user, "profile", None), "photo", "")],
        "medicine-photographs": list(Medicine.objects.filter(user=user).values_list("photo", flat=True)),
        "healthcare-reports": list(GeneratedReport.objects.filter(user=user).values_list("path", flat=True)),
    }
    for bucket, names in paths.items():
        for name in names:
            transaction.on_commit(lambda b=bucket, n=name: remove(b, n), robust=True)
    user.delete()


def create_account(form):
    user = form.save(commit=False)
    user.username = form.cleaned_data["email"]
    user.save()
    Profile.objects.create(user=user, full_name=form.cleaned_data["full_name"],
                           mobile=form.cleaned_data["mobile"], consent_at=timezone.now())
    Preferences.objects.create(user=user)
    ChannelPreference.objects.create(user=user)
    return user


def save_profile(user, form, prefs, channels):
    profile = form.instance
    child = user.role == User.Role.CHILD
    previous = profile.photo
    if form.cleaned_data["upload"]:
        profile.photo = store_photo("profile-photographs", user, form.cleaned_data["upload"])
        transaction.on_commit(lambda: remove("profile-photographs", previous), robust=True)
    form.save()
    from accounts.models import VerifiedContact
    import re
    contacts = VerifiedContact.objects.filter(user=user)
    contacts.exclude(mobile=re.sub(r"[ ()-]", "", profile.mobile)).update(mobile=None)
    if not child:
        contacts.exclude(email=form.cleaned_data["email"]).update(email=None)
        user.email = user.username = form.cleaned_data["email"]
        user.save(update_fields=["email","username"])
    prefs.theme = form.cleaned_data["theme"]
    prefs.private_alerts = form.cleaned_data["private_alerts"]
    prefs.save()
    channels.email = form.cleaned_data.get("email_alerts", False)
    sms_on = False if child else bool(form.cleaned_data.get("sms_alerts", False))
    wa_on = False if child else bool(form.cleaned_data.get("whatsapp_alerts", False))
    if sms_on and not channels.sms:
        channels.sms_consent_at = timezone.now()
    elif not sms_on:
        channels.sms_consent_at = None
    if wa_on and not channels.whatsapp:
        channels.whatsapp_consent_at = timezone.now()
    elif not wa_on:
        channels.whatsapp_consent_at = None
    channels.sms = sms_on
    channels.whatsapp = wa_on
    channels.save()
