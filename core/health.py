"""Non-sensitive readiness checks and operator failure signals."""
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.http import require_safe

from administration.models import JobRun
from django.db.models import Q
from notifications.models import Notification
from notifications.messaging import sms_enabled, whatsapp_enabled


def readiness_findings():
    findings = []
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            if cursor.fetchone() != (1,):
                findings.append("database")
    except Exception:
        findings.append("database")
    marker = "health:" + uuid.uuid4().hex
    try:
        cache.set(marker, 1, timeout=15)
        if cache.get(marker) != 1:
            findings.append("cache")
        cache.delete(marker)
    except Exception:
        findings.append("cache")
    return findings


def operational_findings(*, require_backup=False):
    findings = readiness_findings()
    if "database" in findings:
        return findings
    now = timezone.now()
    limits = {"health-reminders": timedelta(minutes=5),
              "notification-delivery": timedelta(minutes=5)}
    if require_backup:
        limits["database-backup"] = timedelta(hours=26)
    try:
        jobs = {job.job: job for job in JobRun.objects.filter(job__in=limits)}
        for name, limit in limits.items():
            job = jobs.get(name)
            if not job or not job.last_success or job.last_error or now - job.last_success > limit:
                findings.append(name)
        # A successful worker heartbeat alone does not demonstrate delivery.
        # Check pending enabled channels in the recent retry window, without
        # returning notification contents, account identities or counts.
        pending = Q(user__channels__email=True, email_sent=False)
        if settings.VAPID_PRIVATE_KEY and settings.VAPID_SUBJECT:
            pending |= Q(user__channels__push=True, push_sent=False, user__subscription__isnull=False)
        if sms_enabled():
            pending |= Q(user__channels__sms=True, sms_sent=False)
        if whatsapp_enabled():
            pending |= Q(user__channels__whatsapp=True, whatsapp_sent=False)
        if Notification.objects.filter(
            pending, dismissed=False, user__is_active=True,
            created_at__gte=now - timedelta(minutes=45),
            created_at__lt=now - timedelta(minutes=5),
        ).exists():
            findings.append("notification-backlog")
    except Exception:
        findings.append("job-monitor")
    return findings


def _response(findings):
    response = JsonResponse({"status": "unavailable" if findings else "ok"},
                            status=503 if findings else 200)
    response["Cache-Control"] = "no-store"
    return response


@require_safe
def ready(request):
    return _response(readiness_findings())


@require_safe
def reminders_ready(request):
    return _response(operational_findings(require_backup=bool(settings.BACKUP_DIR)))
