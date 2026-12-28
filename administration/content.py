import time

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.core.cache import cache
from django.db import connection
from django.db.models import F
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.crypto import salted_hmac

from administration.models import AuditLog, DailyVisit, SiteContent, SiteSettings
from core.security import client_ip
from accounts.admin_security import admin_mfa_required, admin_mfa_verified

PUBLIC_TRACKED_ROUTES = {"home", "about", "features", "how-it-works", "faq", "contact", "privacy", "terms"}
SITE_SETTINGS_CACHE_KEY = "site_settings:v1"
SITE_CONTENT_CACHE_KEY = "site_content:published:v1"
_NO_SETTINGS = "__none__"


def site_settings(request):
    if not hasattr(request, "_medicine_site_settings"):
        if not connection.in_atomic_block:
            cached = cache.get(SITE_SETTINGS_CACHE_KEY)
            if cached == _NO_SETTINGS:
                request._medicine_site_settings = None
                return None
            if cached is not None:
                request._medicine_site_settings = cached
                return cached
        obj = SiteSettings.objects.filter(pk=1).first()
        if not connection.in_atomic_block:
            cache.set(SITE_SETTINGS_CACHE_KEY, obj if obj is not None else _NO_SETTINGS, timeout=300)
        request._medicine_site_settings = obj
    return request._medicine_site_settings


class MaintenanceMode:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path_info in {reverse("google-site-verification"), reverse("health-ready"), reverse("health-reminders")}:
            return self.get_response(request)

        settings_obj = site_settings(request)

        # Password-only, old, or promoted staff sessions must not reach any privileged view.
        if (request.user.is_authenticated and request.user.is_staff
                and admin_mfa_required(settings_obj) and not admin_mfa_verified(request)):
            logout(request)
            login_url = reverse("admin-login")
            auth_paths = {login_url, reverse("django-admin-login"), reverse("login"),
                          reverse("admin-verify-2fa"), reverse("logout")}
            if request.path_info in auth_paths:
                return redirect(login_url)
            return redirect_to_login(request.get_full_path(), login_url)

        # Enforce automatic idle timeout for authenticated staff sessions
        if request.user.is_authenticated and request.user.is_staff:
            timeout_mins = getattr(settings_obj, "admin_idle_timeout_minutes", 30) or 30
            now_ts = int(time.time())
            last_seen = request.session.get("_admin_last_seen")
            if last_seen is not None and (now_ts - int(last_seen)) > timeout_mins * 60:
                actor = request.user
                logout(request)
                AuditLog.objects.create(actor=actor, action="Admin session expired due to inactivity")
                messages.info(request, "Your administrator session expired due to inactivity.")
                return redirect("admin-login")
            if last_seen is None or (now_ts - int(last_seen)) >= 60:
                request.session["_admin_last_seen"] = now_ts

        if (
            not request.path_info.startswith(("/admin", "/django-admin/", "/static/", "/logout/", "/site-media/"))
            and not request.user.is_staff
        ):
            if settings_obj and settings_obj.maintenance:
                if request.path_info.startswith("/api/"):
                    response = HttpResponse(
                        "Medicine-Timing is temporarily unavailable. Please try again later.",
                        content_type="text/plain; charset=utf-8",
                        status=503,
                    )
                else:
                    response = render(
                        request, "public/maintenance.html", {"site_name": settings_obj.name}, status=503,
                    )
                response["Retry-After"] = "300"
                response["Cache-Control"] = "no-store"
                return response

        response = self.get_response(request)

        # Lightweight privacy-safe daily visitor/pageview counter on public HTML GETs
        if (
            request.method == "GET"
            and response.status_code == 200
            and not request.user.is_staff
            and request.resolver_match
            and request.resolver_match.url_name in PUBLIC_TRACKED_ROUTES
        ):
            today = timezone.localdate()
            visitor_hash = salted_hmac(f"visit:{today.isoformat()}", client_ip(request)).hexdigest()
            is_unique = cache.add(f"visit:{today.isoformat()}:{visitor_hash}", 1, timeout=86400)
            visit_day_key = f"visit-day:{today.isoformat()}"
            if connection.in_atomic_block or not cache.get(visit_day_key):
                DailyVisit.objects.get_or_create(day=today)
                if not connection.in_atomic_block:
                    cache.set(visit_day_key, 1, timeout=86400)
            updates = {"views": F("views") + 1}
            if is_unique:
                updates["unique_visitors"] = F("unique_visitors") + 1
            if not DailyVisit.objects.filter(day=today).update(**updates):
                DailyVisit.objects.get_or_create(day=today)
                DailyVisit.objects.filter(day=today).update(**updates)

        return response


def public_content(request):
    route = request.resolver_match.url_name if request.resolver_match else None
    settings_obj = site_settings(request)
    if route not in {"home", "about", "features", "how-it-works", "contact", "faq", "privacy", "terms"}:
        return {"website_settings": settings_obj}
    entries = None if connection.in_atomic_block else cache.get(SITE_CONTENT_CACHE_KEY)
    if entries is None:
        entries = list(SiteContent.objects.filter(published=True).order_by("position", "pk"))
        if not connection.in_atomic_block:
            cache.set(SITE_CONTENT_CACHE_KEY, entries, timeout=300)
    return {
        "website_settings": settings_obj,
        "site_banner": next((entry for entry in entries if entry.kind == "banner"), None),
        "site_contact": next((entry for entry in entries if entry.kind == "contact"), None),
        "site_footer": next((entry for entry in entries if entry.kind == "footer"), None),
        "site_faqs": [entry for entry in entries if entry.kind == "faq"],
        "site_sections": [entry for entry in entries if entry.kind == "page" and entry.page == route],
    }
