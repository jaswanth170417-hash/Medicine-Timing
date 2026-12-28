import logging
import secrets
import unicodedata

from django.conf import settings
from django.core.cache import cache
from django.http import JsonResponse
from django.utils.crypto import salted_hmac


class RequestSummary(logging.Filter):
    """Keep user input, paths and query strings out of production request logs."""
    def filter(self, record):
        record.msg = "HTTP request failed (status %s)"
        record.args = (getattr(record, "status_code", "unknown"),)
        record.exc_info = record.exc_text = None
        return True


def rate_key(scope, identity):
    return "rate:" + salted_hmac(scope, str(identity)).hexdigest()


def login_limited(request, identifier):
    # Count across clients so switching between browser and mobile does not reset limits.
    return (over_limit("login-ip", client_ip(request), 40)
            or over_limit("login-account", identifier, 8))


def login_succeeded(identifier):
    cache.delete(rate_key("login-account", identifier))


def over_limit(scope, identity, limit, seconds=300):
    key = rate_key(scope, identity)
    if cache.add(key, 1, timeout=seconds):
        return False
    try:
        return cache.incr(key) > limit
    except ValueError:  # expired between add and increment
        return False


def client_ip(request):
    if settings.TRUST_PROXY_IP and request.META.get("HTTP_X_REAL_IP"):
        return request.META["HTTP_X_REAL_IP"]
    return request.META.get("REMOTE_ADDR", "")


class BrowserSecurity:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.csp_nonce = secrets.token_urlsafe(24)
        response = self.get_response(request)
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.setdefault("X-Content-Type-Options", "nosniff")
        if request.user.is_authenticated or request.path.startswith(("/api/", "/identity/", "/password/", "/admin/", "/admin-dashboard/", "/django-admin/", "/login/", "/register/")):
            response["Cache-Control"] = "private, no-store"
        if response.get("Content-Type", "").startswith("text/html"):
            google = " https://accounts.google.com" if settings.GOOGLE_CLIENT_ID and request.path == "/login/" else ""
            turnstile = " https://challenges.cloudflare.com" if (
                settings.SIGNUP_BOT_PROTECTION and request.path == "/register/"
            ) else ""
            site_cfg = getattr(request, "_medicine_site_settings", None)
            ga_script = ""
            ga_connect = ""
            if site_cfg and getattr(site_cfg, "analytics_id", "") and not getattr(request.user, "is_staff", False):
                ga_script = " https://www.googletagmanager.com"
                ga_connect = " https://www.googletagmanager.com https://www.google-analytics.com https://*.google-analytics.com"
            response["Content-Security-Policy"] = (
                "default-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; "
                "form-action 'self'; img-src 'self' data: https:; "
                f"script-src 'self' 'nonce-{request.csp_nonce}'{google}{ga_script}{turnstile}; "
                f"style-src 'self' 'unsafe-inline'{google}; frame-src 'self'{google}{turnstile}; connect-src 'self'{google}{ga_connect}{turnstile}"
            )
            if google:
                response["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
        return response

    def process_view(self, request, view, args, kwargs):
        if request.method not in {"POST", "PATCH"}:
            return
        path = request.path_info
        groups = {
            "/register/": ("signup", 10), "/api/v1/auth/register/": ("signup", 10),
            "/password/reset/": ("reset", 8), "/django-admin/login/": ("admin", 12),
            "/admin/sign-in/": ("admin-portal", 20), "/admin/verify-2fa/": ("admin-2fa", 12),
            "/password/change/": ("password", 12), "/profile/delete/": ("delete", 8),
            "/api/v1/auth/login/": ("api-login", 30),
        }
        if path in ("/profile/", "/api/v1/profile/") and request.user.is_authenticated:
            if over_limit("profile", request.user.pk, 15):
                return JsonResponse({"detail":"Please wait before saving settings again."}, status=429)
        if path == "/password/reset/":
            email = unicodedata.normalize("NFKC", request.POST.get("email", "").strip()).casefold()
            if email and over_limit("reset-email", email, 5, 900):
                response = JsonResponse({"detail":"Too many attempts. Please try again later."}, status=429)
                response["Retry-After"] = "900"
                return response
        if path in groups:
            scope, limit = groups[path]
            if over_limit(scope, client_ip(request), limit):
                response = JsonResponse({"detail":"Too many attempts. Please try again later."}, status=429)
                response["Retry-After"] = "300"
                return response
