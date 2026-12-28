import os
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
import dj_database_url
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
DEBUG = os.getenv("DJANGO_DEBUG") == "1"
CSRF_FAILURE_VIEW = "core.views.forbidden"
SECRET_KEY = (os.getenv("DJANGO_SECRET_KEY") or "local-only-medicine-timing-development-key") if DEBUG else os.environ["DJANGO_SECRET_KEY"]
ALLOWED_HOSTS = [h.strip() for h in os.getenv("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = os.getenv("DJANGO_TRUSTED_ORIGINS", "").split()
DATABASES = {"default": dj_database_url.parse(
    os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR / 'development.sqlite3'}") if DEBUG else os.environ["DATABASE_URL"],
    conn_health_checks=True, conn_max_age=60,
)}
REPORT_ENCRYPTION_KEY = os.getenv("REPORT_ENCRYPTION_KEY") or (SECRET_KEY if DEBUG else "")
# Optional read-only fallback for reports encrypted with the previous effective key.
REPORT_LEGACY_ENCRYPTION_KEY = os.getenv("REPORT_LEGACY_ENCRYPTION_KEY", "")
SIGNUP_BOT_PROTECTION = not DEBUG or os.getenv("SIGNUP_BOT_PROTECTION") == "1"
# Mandatory in production. Development may exercise the same flow via the site setting.
ADMIN_MFA_REQUIRED = not DEBUG
TURNSTILE_SITE_KEY = os.getenv("TURNSTILE_SITE_KEY", "").strip()
TURNSTILE_SECRET_KEY = os.getenv("TURNSTILE_SECRET_KEY", "").strip()
# Backup keys are separate from both report encryption and Django signing.
# Development uses a distinct local-only fixture; no production fallback.
BACKUP_ENCRYPTION_KEY = os.getenv("BACKUP_ENCRYPTION_KEY") or (
    "local-only-backup-encryption-fixture-not-for-production" if DEBUG else ""
)
BACKUP_DIR = os.getenv("BACKUP_DIR", "")
BACKUP_ALLOW_WEB_RESTORE = DEBUG
HEALTH_CHECK_ALERT_EMAIL = os.getenv("HEALTH_CHECK_ALERT_EMAIL", "")
TRUST_PROXY_IP = os.getenv("TRUST_PROXY_IP") == "1"
if not DEBUG:
    if len(SECRET_KEY) < 50 or len(set(SECRET_KEY)) < 5 or SECRET_KEY.startswith("django-insecure-"):
        raise ImproperlyConfigured("Configure a strong, unique DJANGO_SECRET_KEY.")
    if (len(REPORT_ENCRYPTION_KEY) < 32 or len(set(REPORT_ENCRYPTION_KEY)) < 5
            or REPORT_ENCRYPTION_KEY == SECRET_KEY):
        raise ImproperlyConfigured("Set an independent, long random REPORT_ENCRYPTION_KEY; see the security rollout notes.")
    if REPORT_LEGACY_ENCRYPTION_KEY and (len(REPORT_LEGACY_ENCRYPTION_KEY) < 32
                                         or REPORT_LEGACY_ENCRYPTION_KEY == REPORT_ENCRYPTION_KEY):
        raise ImproperlyConfigured("Configure the previous effective report key only when it differs from the current key.")
    explicit_hosts = os.getenv("DJANGO_ALLOWED_HOSTS") and ALLOWED_HOSTS
    if not (explicit_hosts or os.getenv("RENDER_EXTERNAL_HOSTNAME")) or "*" in ALLOWED_HOSTS:
        raise ImproperlyConfigured("Set explicit production hosts.")
    if any(not origin.startswith("https://") or "*" in origin for origin in CSRF_TRUSTED_ORIGINS):
        raise ImproperlyConfigured("Only explicit HTTPS CSRF origins are supported.")
    if DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
        raise ImproperlyConfigured("Production requires PostgreSQL.")
    options = DATABASES["default"].setdefault("OPTIONS", {})
    if options.setdefault("sslmode", "require") not in {"require", "verify-ca", "verify-full"}:
        raise ImproperlyConfigured("Production database connections require TLS.")
    if not os.getenv("REDIS_URL"):
        raise ImproperlyConfigured("Configure shared Redis for rate limits and workers.")

INSTALLED_APPS = [
    "rest_framework",
    "django.contrib.admin", "django.contrib.auth", "django.contrib.contenttypes",
    "django.contrib.sessions", "django.contrib.messages", "django.contrib.staticfiles",
    "accounts", "medicines", "appointments", "reminders", "inventory",
    "notifications", "reports", "administration", "dashboard", "calendar_module", "core",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware", "whitenoise.middleware.WhiteNoiseMiddleware", "django.middleware.gzip.GZipMiddleware", "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware", "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware", "django.contrib.auth.middleware.AuthenticationMiddleware",
    "core.security.BrowserSecurity", "administration.content.MaintenanceMode", "core.middleware.preferences", "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [{
    "BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [BASE_DIR / "templates"],
    "APP_DIRS": True, "OPTIONS": {"context_processors": [
        "accounts.identity.options", "django.template.context_processors.request", "django.contrib.auth.context_processors.auth",
        "django.contrib.messages.context_processors.messages", "core.metadata.page_metadata", "administration.content.public_content",
    ]},
}]
ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
AUTH_USER_MODEL = "accounts.User"
AUTH_PASSWORD_VALIDATORS = [{"NAME": "django.contrib.auth.password_validation." + name} for name in (
    "UserAttributeSimilarityValidator", "MinimumLengthValidator", "CommonPasswordValidator", "NumericPasswordValidator",
)]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "dashboard"
LOGOUT_REDIRECT_URL = "home"
LANGUAGE_CODE = "en"
LANGUAGES = [("en", "English"), ("te", "Telugu"), ("hi", "Hindi")]
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "UTC"
USE_TZ = True
STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
PRIVATE_MEDIA_ROOT = os.getenv("PRIVATE_MEDIA_ROOT","")
MEDIA_ROOT = PRIVATE_MEDIA_ROOT or BASE_DIR / "private-media"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
SESSION_COOKIE_HTTPONLY = CSRF_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = CSRF_COOKIE_SAMESITE = "Lax"
SECURE_REFERRER_POLICY = "same-origin"
SECURE_HSTS_INCLUDE_SUBDOMAINS = not DEBUG and os.getenv("HSTS_SUBDOMAINS") == "1"
SECURE_HSTS_PRELOAD = SECURE_HSTS_INCLUDE_SUBDOMAINS and os.getenv("HSTS_PRELOAD") == "1"
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_SSL_REDIRECT = SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = not DEBUG
SECURE_HSTS_SECONDS = 31536000 if not DEBUG else 0
DATA_UPLOAD_MAX_MEMORY_SIZE = 6 * 1024 * 1024
CELERY_BROKER_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
CELERY_BEAT_SCHEDULE = {"health-reminders": {"task": "reminders.tasks.tick", "schedule": 60}}
if not DEBUG and os.getenv("REDIS_URL"):
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": os.getenv("CACHE_URL") or CELERY_BROKER_URL, "KEY_PREFIX": "medtime"}}
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache",
                          "LOCATION": "medicine-timing-local"}}
SMTP_HOST = os.getenv("SMTP_HOST", "").strip()
EMAIL_BACKEND = (
    "django.core.mail.backends.smtp.EmailBackend"
    if SMTP_HOST or not DEBUG else "django.core.mail.backends.console.EmailBackend"
)
EMAIL_HOST = SMTP_HOST or "localhost"
EMAIL_PORT = int(os.getenv("SMTP_PORT", "587"))
EMAIL_HOST_USER = os.getenv("SMTP_USER", "")
EMAIL_HOST_PASSWORD = os.getenv("SMTP_PASSWORD", "")
SMTP_SECURITY = os.getenv("SMTP_SECURITY", "starttls").strip().lower()
if SMTP_SECURITY not in {"starttls", "ssl", "none"}:
    raise ValueError("SMTP_SECURITY must be starttls, ssl, or none.")
EMAIL_USE_TLS = SMTP_SECURITY == "starttls"
EMAIL_USE_SSL = SMTP_SECURITY == "ssl"
EMAIL_TIMEOUT = 15
BREVO_API_KEY = os.getenv("BREVO_API_KEY", "").strip()
BREVO_FROM_EMAIL = os.getenv("BREVO_FROM_EMAIL", "").strip()
RESEND_API_KEY = os.getenv("RESEND_API_KEY", "").strip()
RESEND_FROM_EMAIL = os.getenv("RESEND_FROM_EMAIL", "").strip()
DEFAULT_FROM_EMAIL = os.getenv("SMTP_FROM") or EMAIL_HOST_USER or "medicine-timing@localhost"
if RESEND_API_KEY:
    EMAIL_BACKEND = "core.email_backend.ResendEmailBackend"
    DEFAULT_FROM_EMAIL = RESEND_FROM_EMAIL or DEFAULT_FROM_EMAIL
MISSED_AFTER_MINUTES = int(os.getenv("MISSED_AFTER_MINUTES", "120"))
SUPABASE_URL = os.getenv("SUPABASE_URL", "").rstrip("/")
SUPABASE_STORAGE_KEY = os.getenv("SUPABASE_STORAGE_KEY", "")
SUPABASE_STORAGE_TRUSTED_HOST = os.getenv("SUPABASE_STORAGE_TRUSTED_HOST", "").strip()
if SUPABASE_URL:
    from core.storage_security import storage_origin
    try:
        SUPABASE_URL = storage_origin(SUPABASE_URL, SUPABASE_STORAGE_TRUSTED_HOST)
    except ValueError as exc:
        raise ImproperlyConfigured(str(exc)) from None
    if not SUPABASE_STORAGE_KEY:
        raise ImproperlyConfigured("Private storage credential is missing.")
VAPID_PUBLIC_KEY = os.getenv("VAPID_PUBLIC_KEY", "")
VAPID_PRIVATE_KEY = os.getenv("VAPID_PRIVATE_KEY", "")
VAPID_SUBJECT = os.getenv("VAPID_SUBJECT", "")


if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
    CSRF_TRUSTED_ORIGINS.append("https://" + os.environ["RENDER_EXTERNAL_HOSTNAME"])

WHITENOISE_MAX_AGE = 0 if DEBUG else 31536000
if not DEBUG:
    STORAGES = {
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }

AUTHENTICATION_BACKENDS = ["accounts.backends.CareBackend", "django.contrib.auth.backends.ModelBackend"]

REST_FRAMEWORK = {
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "NUM_PROXIES": 1 if TRUST_PROXY_IP else 0,
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.UserRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {"user":"120/min"},
}
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID","")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID","")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN","")
TWILIO_VERIFY_SID = os.getenv("TWILIO_VERIFY_SID","")
TWILIO_SMS_FROM = os.getenv("TWILIO_SMS_FROM", "").strip()
TWILIO_WHATSAPP_FROM = os.getenv("TWILIO_WHATSAPP_FROM", "").strip()

SMS_PROVIDER = os.getenv("SMS_PROVIDER", "").strip().lower()
FAST2SMS_API_KEY = os.getenv("FAST2SMS_API_KEY", "").strip()
FAST2SMS_ROUTE = os.getenv("FAST2SMS_ROUTE", "q").strip()
FAST2SMS_SENDER_ID = os.getenv("FAST2SMS_SENDER_ID", "").strip()
FAST2SMS_TEMPLATE_ID = os.getenv("FAST2SMS_TEMPLATE_ID", "").strip()
MSG91_AUTH_KEY = os.getenv("MSG91_AUTH_KEY", "").strip()
MSG91_TEMPLATE_ID = os.getenv("MSG91_TEMPLATE_ID", "").strip()
MSG91_SENDER_ID = os.getenv("MSG91_SENDER_ID", "").strip()

WHATSAPP_PROVIDER = os.getenv("WHATSAPP_PROVIDER", "").strip().lower()
META_WA_TOKEN = os.getenv("META_WA_TOKEN", "").strip()
META_WA_PHONE_NUMBER_ID = os.getenv("META_WA_PHONE_NUMBER_ID", "").strip()
META_WA_API_VERSION = os.getenv("META_WA_API_VERSION", "v21.0").strip()
META_WA_TEMPLATE_NAME = os.getenv("META_WA_TEMPLATE_NAME", "").strip()
META_WA_TEMPLATE_LANG = os.getenv("META_WA_TEMPLATE_LANG", "en_US").strip()
META_WA_VERIFY_TOKEN = os.getenv("META_WA_VERIFY_TOKEN", "").strip()
META_WA_APP_SECRET = os.getenv("META_WA_APP_SECRET", "").strip()

DEFAULT_COUNTRY_CODE = os.getenv("DEFAULT_COUNTRY_CODE", "+91").strip()
MESSAGING_TIMEOUT = int(os.getenv("MESSAGING_TIMEOUT", "12"))
MESSAGING_RATE_LIMIT_MANUAL = int(os.getenv("MESSAGING_RATE_LIMIT_MANUAL", "10"))
MESSAGING_RATE_LIMIT_AUTO = int(os.getenv("MESSAGING_RATE_LIMIT_AUTO", "20"))
MESSAGING_WEBHOOK_BASE_URL = os.getenv("MESSAGING_WEBHOOK_BASE_URL", "").rstrip("/")

if not DEBUG:
    LOGGING = {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"summary": {"()": "core.security.RequestSummary"}},
        "handlers": {
            "http": {"class": "logging.StreamHandler", "filters": ["summary"]},
            "reset": {"class": "logging.StreamHandler"},
        },
        "loggers": {
            name: {"handlers": ["http"], "level": "WARNING", "propagate": False}
            for name in ("django.request", "django.security")
        } | {"accounts.forms": {"handlers": ["reset"], "level": "INFO", "propagate": False}},
    }
