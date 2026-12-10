import hashlib
import json

from django.contrib import messages
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.http import Http404, HttpResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.forms import ProfileForm, Registration
from accounts.models import Preferences, Profile
from core.forms import store_photo
from core.storage import remove, serve
from notifications.models import ChannelPreference

def sign_in(request):
    if request.user.is_authenticated:
        return redirect("admin-dashboard" if request.user.is_staff else "dashboard")
    if request.method == "POST":
        email = request.POST.get("email", "").strip().lower()
        parts = [email, request.META.get("REMOTE_ADDR", "")]
        keys = ["attempt:" + hashlib.sha256(part.encode()).hexdigest() for part in parts]
        for key, limit in zip(keys, (8, 40)):
            cache.add(key, 0, timeout=300)
            if cache.incr(key) > limit:
                return render(request, "public/error.html", {"code": 429, "title": "Too many login attempts. Try again shortly."}, status=429)
        user = authenticate(request, username=email, password=request.POST.get("password", ""))
        if user:
            cache.delete(keys[0])
            login(request, user)
            request.session.set_expiry(60 * 60 * 24 * 30 if request.POST.get("remember") else 0)
            return redirect("admin-dashboard" if user.is_staff else "dashboard")
        messages.error(request, "Check your email address and password.")
    return render(request, "accounts/login.html")

def register(request):
    form = Registration(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save(commit=False)
                user.username = form.cleaned_data["email"]
                user.save()
                Profile.objects.create(user=user, full_name=form.cleaned_data["full_name"],
                                       mobile=form.cleaned_data["mobile"], consent_at=timezone.now())
                Preferences.objects.create(user=user)
                ChannelPreference.objects.create(user=user)
        except IntegrityError:
            form.add_error("email", "This email already has an account.")
        else:
            login(request, user)
            request.session.set_expiry(0)
            return redirect("dashboard")
    return render(request, "components/form.html", {"form": form, "title": "Create account"})

@login_required
def profile(request):
    user = request.user
    profile, _ = Profile.objects.get_or_create(user=user, defaults={"full_name": user.get_full_name() or user.username,
                                                                    "consent_at": timezone.now()})
    prefs, _ = Preferences.objects.get_or_create(user=user)
    channels, _ = ChannelPreference.objects.get_or_create(user=user)
    initial = {"email": user.email, "theme": prefs.theme, "private_alerts": prefs.private_alerts, "email_alerts": channels.email}
    form = ProfileForm(request.POST or None, request.FILES or None, instance=profile, initial=initial)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            previous = profile.photo
            if form.cleaned_data["upload"]:
                profile.photo = store_photo("profile-photographs", user, form.cleaned_data["upload"])
                transaction.on_commit(lambda: remove("profile-photographs", previous), robust=True)
            form.save()
            user.email = user.username = form.cleaned_data["email"]
            user.save(update_fields=["email","username"])
            prefs.theme = form.cleaned_data["theme"]
            prefs.private_alerts = form.cleaned_data["private_alerts"]
            prefs.save()
            channels.email = form.cleaned_data["email_alerts"]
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

    data = {"account": {"email": user.email, "created": user.date_joined}}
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
def delete(request):
    user = request.user
    if not user.check_password(request.POST.get("password", "")):
        messages.error(request, "Enter your current password to delete your account.")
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
