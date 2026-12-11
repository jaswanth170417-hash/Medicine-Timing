import hashlib
import json
from urllib.parse import urlsplit

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_http_methods, require_POST

from accounts.forms import ProfileForm, Registration
from accounts.models import Preferences, Profile, User
from core.forms import store_photo
from core.storage import remove, serve
from notifications.models import ChannelPreference

ROLE_LOGIN = {User.Role.MEMBER: "login", User.Role.PARENT: "parent-login", User.Role.CHILD: "child-login"}


@require_http_methods(["GET", "POST", "HEAD"])
def sign_in(request, *, portal=User.Role.MEMBER):
    destination = request.POST.get("next", "") if request.method == "POST" else request.GET.get("next", "")
    login_paths = {reverse(name) for name in (*ROLE_LOGIN.values(), "admin-login")}
    if (not url_has_allowed_host_and_scheme(destination, {request.get_host()}, require_https=request.is_secure())
            or urlsplit(destination).path in login_paths):
        destination = ""
    if request.user.is_authenticated:
        if portal == "admin" and not request.user.is_staff:
            messages.info(request, "Sign out of your current account before using an administrator account.")
            return redirect("dashboard")
        if portal in {User.Role.PARENT, User.Role.CHILD} and (request.user.is_staff or request.user.role != portal):
            messages.info(request, "Sign out of your current account before switching sign-in types.")
            return redirect("dashboard")
        return sign_in_destination(request.user, destination)

    identifier = ""
    if request.method == "POST":
        field = "username" if portal == User.Role.CHILD else "email"
        identifier = request.POST.get(field, "").strip().lower()[:150]
        parts = [identifier, request.META.get("REMOTE_ADDR", "")]
        keys = ["attempt:" + hashlib.sha256(part.encode()).hexdigest() for part in parts]
        for key, limit in zip(keys, (8, 40)):
            cache.add(key, 0, timeout=300)
            if cache.incr(key) > limit:
                return render(request, "public/error.html", {"code": 429, "title": "Too many login attempts. Try again shortly."}, status=429)

        user = authenticate(request, username=identifier, password=request.POST.get("password", ""))
        if user and portal == User.Role.MEMBER and (user.is_staff or user.role != User.Role.MEMBER):
            messages.info(request, "Choose the sign-in page for your account type.")
            return redirect("admin-login" if user.is_staff else ROLE_LOGIN[user.role])
        allowed = user and (user.is_staff if portal == "admin" else not user.is_staff and user.role == portal)
        if allowed:
            cache.delete(keys[0])
            login(request, user)
            remember = portal in {User.Role.MEMBER, User.Role.PARENT} and request.POST.get("remember")
            request.session.set_expiry(60 * 60 * 24 * 30 if remember else 0)
            return sign_in_destination(user, destination)
        messages.error(request, "Check your username and password." if portal in {User.Role.CHILD, User.Role.PARENT, "admin"}
                       else "Check your email address and password.")

    return render(request, "accounts/login.html", {"next": destination, "portal": portal, "identifier": identifier})


def sign_in_destination(user, destination):
    if destination:
        return redirect(destination)
    if user.is_staff:
        return redirect("admin-dashboard")
    return redirect("family" if user.role == User.Role.PARENT else "dashboard")


def register(request, *, parent=False):
    if request.user.is_authenticated:
        return sign_in_destination(request.user, "")
    form = Registration(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save(commit=False)
                user.username = form.cleaned_data["email"]
                user.role = User.Role.PARENT if parent else User.Role.MEMBER
                user.save()
                Profile.objects.create(user=user, full_name=form.cleaned_data["full_name"],
                                       mobile=form.cleaned_data["mobile"], consent_at=timezone.now())
                Preferences.objects.create(user=user)
                ChannelPreference.objects.create(user=user)
        except IntegrityError:
            form.add_error("email", "This email already has an account.")
        else:
            login(request, user, backend="accounts.backends.CareBackend")
            request.session.set_expiry(0)
            return sign_in_destination(user, "")
    title = "Create a parent account" if parent else "Create account"
    return render(request, "components/form.html", {"form": form, "title": title, "registration": True})

@login_required
def profile(request):
    user = request.user
    profile, _ = Profile.objects.get_or_create(user=user, defaults={"full_name": user.get_full_name() or user.username,
                                                                    "consent_at": timezone.now()})
    prefs, _ = Preferences.objects.get_or_create(user=user)
    channels, _ = ChannelPreference.objects.get_or_create(user=user)
    initial = {"email": user.email, "theme": prefs.theme, "private_alerts": prefs.private_alerts, "email_alerts": channels.email}
    form = ProfileForm(request.POST or None, request.FILES or None, instance=profile, initial=initial)
    child = user.role == User.Role.CHILD
    if child:
        for field in ("email", "mobile", "email_alerts"):
            del form.fields[field]
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            previous = profile.photo
            if form.cleaned_data["upload"]:
                profile.photo = store_photo("profile-photographs", user, form.cleaned_data["upload"])
                transaction.on_commit(lambda: remove("profile-photographs", previous), robust=True)
            form.save()
            if not child:
                user.email = user.username = form.cleaned_data["email"]
                user.save(update_fields=["email","username"])
            prefs.theme = form.cleaned_data["theme"]
            prefs.private_alerts = form.cleaned_data["private_alerts"]
            prefs.save()
            channels.email = form.cleaned_data.get("email_alerts", False)
            channels.save()
        messages.success(request, "Settings saved.")
        return redirect("profile")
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

    account = {"role": user.role, "created": user.date_joined}
    if user.role == User.Role.CHILD:
        account["username"] = user.username
    else:
        account["email"] = user.email
    if user.role == User.Role.PARENT:
        account["child_logins"] = list(user.children.values("username", "date_joined", "is_active"))
    data = {"account": account}
    relations = {
        "accounts.Profile":"user", "accounts.Preferences":"user", "medicines.Medicine":"user",
        "medicines.Schedule":"medicine__user", "reminders.Reminder":"medicine__user",
        "reminders.MedicationLog":"reminder__medicine__user", "appointments.Doctor":"user",
        "appointments.Appointment":"user", "appointments.AppointmentReminder":"appointment__user",
        "inventory.Inventory":"medicine__user", "inventory.Refill":"inventory__medicine__user",
        "notifications.Notification":"user", "notifications.ChannelPreference":"user",
        "reports.GeneratedReport":"user",
    }
    for model, owner in relations.items():
        data[model] = list(apps.get_model(model).objects.filter(**{owner:user}).values())
    response = HttpResponse(json.dumps(data, cls=DjangoJSONEncoder, ensure_ascii=False), content_type="application/json")
    response["Content-Disposition"] = 'attachment; filename="medicine-timing-data.json"'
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
        messages.error(request, "A linked child account remains. Delete it from the child’s profile before deleting your parent account.")
        return redirect("profile")
    from medicines.models import Medicine
    from reports.models import GeneratedReport
    paths = {
        "profile-photographs": [getattr(getattr(user, "profile", None), "photo", "")],
        "medicine-photographs": list(Medicine.objects.filter(user=user).values_list("photo", flat=True)),
        "healthcare-reports": list(GeneratedReport.objects.filter(user=user).values_list("path", flat=True)),
    }
    for bucket, names in paths.items():
        for name in names:
            remove(bucket, name)
    logout(request)
    user.delete()
    return redirect("home")
