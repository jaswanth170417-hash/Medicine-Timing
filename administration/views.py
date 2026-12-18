import csv
import shutil
import sys
import tempfile
import time as pytime
from datetime import timedelta
from functools import wraps
from pathlib import Path

import django
from django.conf import settings
from django.contrib import messages
from django.contrib.admin import site
from django.contrib.auth.decorators import login_required
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import DatabaseError, connection, transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from accounts.models import User
from administration.forms import AnnouncementForm
from administration.models import (
    Announcement,
    AuditLog,
    DailyVisit,
    EmailLog,
    JobRun,
    SiteContent,
    SiteSettings,
    SupportTicket,
)
from appointments.models import AppointmentReminder
from core.metadata import PUBLIC_PAGES
from notifications.models import Notification
from reminders.models import Reminder


def operations(request):
    if not request.user.has_perm("administration.view_jobrun"):
        raise PermissionDenied
    AuditLog.objects.create(actor=request.user, action="Viewed aggregate service statistics")
    return render(request, "admin/operations.html", {**site.each_context(request), "totals": service_totals()})


def service_totals():
    users = User.objects.aggregate(
        total=Count("pk"),
        active=Count("pk", filter=Q(is_active=True)),
    )
    tickets = SupportTicket.objects.aggregate(
        total=Count("pk"),
        open=Count("pk", filter=Q(resolved=False)),
    )
    return [
        ("Registered accounts", users["total"]),
        ("Active accounts", users["active"]),
        ("Disabled accounts", users["total"] - users["active"]),
        ("Total enquiries", tickets["total"]),
        ("Open enquiries", tickets["open"]),
        ("Public pages", len(PUBLIC_PAGES)),
        ("In-app notifications created", Notification.objects.count()),
        ("Email notifications sent", Notification.objects.filter(email_sent=True).count()),
        ("Browser notifications accepted by provider", Notification.objects.filter(push_sent=True).count()),
        ("Appointment notifications created", AppointmentReminder.objects.filter(delivered_at__isnull=False).count()),
    ]


def overview_kpis(today_views=None):
    return _overview_summary(today_views=today_views)[0]


def _overview_summary(today_views=None):
    users = User.objects.aggregate(
        total=Count("pk"),
        active=Count("pk", filter=Q(is_active=True)),
    )
    disabled = users["total"] - users["active"]
    tickets = SupportTicket.objects.aggregate(
        total=Count("pk"),
        open=Count("pk", filter=Q(resolved=False)),
        unread=Count("pk", filter=Q(is_read=False)),
    )
    visits = DailyVisit.objects.aggregate(total_views=Sum("views"), total_unique=Sum("unique_visitors"))
    if today_views is None:
        today_views = (
            DailyVisit.objects.filter(day=timezone.localdate()).values_list("views", flat=True).first() or 0
        )
    content = SiteContent.objects.aggregate(
        published_count=Count("pk", filter=Q(published=True)),
        draft_count=Count("pk", filter=Q(published=False)),
    )
    kpis = [
        ("Registered accounts", users["total"], f"{users['active']} active · {disabled} disabled", "user-round"),
        ("Support enquiries", tickets["total"], f"{tickets['open']} open · {tickets['unread']} unread", "mail"),
        ("Website page views", visits["total_views"] or 0, f"{today_views} today · {visits['total_unique'] or 0} unique", "chart-column"),
        ("Public pages", len(PUBLIC_PAGES), f"{content['published_count']} published content items", "layout-dashboard"),
    ]
    return kpis, {"tickets": tickets, "content": content}


def delivery_kpis():
    notifs = Notification.objects.aggregate(
        total=Count("pk"),
        email=Count("pk", filter=Q(email_sent=True)),
        push=Count("pk", filter=Q(push_sent=True)),
    )
    appt_notifs = AppointmentReminder.objects.filter(delivered_at__isnull=False).count()
    return [
        ("In-app notifications", notifs["total"], "bell"),
        ("Email notifications sent", notifs["email"], "mail"),
        ("Browser push accepted", notifs["push"], "upload"),
        ("Appointment alerts", appt_notifs, "calendar-days"),
    ]


def staff_required(view):
    @login_required(login_url="admin-login")
    @wraps(view)
    def checked(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return checked


def require_permission(request, permission):
    if not request.user.has_perm(permission):
        raise PermissionDenied


def audit_query(request):
    logs = AuditLog.objects.select_related("actor")
    query = request.GET.get("audit_q", "").strip()[:150]
    if query:
        logs = logs.filter(
            Q(action__icontains=query)
            | Q(actor__email__icontains=query)
            | Q(actor__username__icontains=query)
        )
    kind = request.GET.get("audit_kind", "")
    if kind == "failed":
        logs = logs.filter(action__icontains="Failed administrator sign-in")
    elif kind == "auth":
        logs = logs.filter(
            Q(action__icontains="Signed in")
            | Q(action__icontains="Signed out")
            | Q(action__icontains="Failed")
            | Q(action__icontains="session")
        )
    elif kind == "accounts":
        logs = logs.filter(
            Q(action__icontains="account")
            | Q(action__icontains="staff")
            | Q(action__icontains="role")
            | Q(action__icontains="password")
        )
    elif kind == "content":
        logs = logs.filter(
            Q(action__icontains="content")
            | Q(action__icontains="announcement")
            | Q(action__icontains="settings")
        )
    return logs.order_by("-created_at", "-pk")


def _active_sessions_summary(request):
    now = timezone.now()
    sessions = list(Session.objects.filter(expire_date__gt=now).order_by("-expire_date")[:50])
    user_ids = []
    decoded = []
    for sess in sessions:
        try:
            data = sess.get_decoded()
        except Exception:
            continue
        uid = data.get("_auth_user_id")
        if uid:
            user_ids.append(uid)
            decoded.append((sess, uid))
    users_by_id = {str(u.pk): u for u in User.objects.filter(pk__in=user_ids)}
    current_key = request.session.session_key
    result = []
    for sess, uid in decoded:
        u = users_by_id.get(str(uid))
        if not u:
            continue
        result.append({
            "key_prefix": sess.session_key[:8],
            "session_pk": sess.session_key,
            "user": u,
            "expire_date": sess.expire_date,
            "is_current": sess.session_key == current_key,
        })
    return result


def dashboard_context(request, section=None):
    user = request.user
    query = request.GET.get("q", "").strip()[:150]
    context = {"query": query}

    if user.has_perm("accounts.view_user") and section in (None, "accounts"):
        from administration.management_views import account_query

        accounts = account_query(request)
        context["accounts"] = Paginator(accounts, 20).get_page(request.GET.get("account_page"))
        if not section:
            context["recent_registrations"] = (
                User.objects.select_related("profile").order_by("-date_joined", "-pk")[:6]
            )

    if user.has_perm("administration.view_supportticket") and section in (None, "support"):
        from administration.management_views import ticket_query

        tickets = ticket_query(request)
        context["tickets"] = Paginator(tickets, 10).get_page(request.GET.get("ticket_page"))

    if user.has_perm("administration.view_announcement") and section in (None, "announcements"):
        announcements = Announcement.objects.order_by("published", "-created_at", "pk")
        context["announcements"] = Paginator(announcements, 10).get_page(request.GET.get("announcement_page"))
        context["announcement_form"] = AnnouncementForm()

    jobs_list = None
    overview_stats = None
    if user.has_perm("administration.view_jobrun") and section in (None, "jobs"):
        counts = dict(
            Reminder.objects.order_by().values("status").annotate(total=Count("pk")).values_list("status", "total")
        )
        context["reminder_counts"] = [(label, counts.get(status, 0)) for status, label in Reminder.Status.choices]
        jobs_list = list(JobRun.objects.order_by("job"))
        context["jobs"] = jobs_list
        if section == "jobs":
            context["delivery_kpis"] = delivery_kpis()
        if not section:
            from administration.reports import HEADERS, activity_rows

            rows = activity_rows("weekly")
            today_views = rows[-1][6] if rows else 0
            context["overview_kpis"], overview_stats = _overview_summary(today_views=today_views)
            context["overview_chart"] = {
                "labels": [row[0] for row in rows],
                "datasets": [
                    {"label": HEADERS[i], "data": [row[i] for row in rows], "borderColor": color}
                    for i, color in enumerate(("#1769AA", "#047F7C", "#9333EA"), start=1)
                ],
            }

    if user.has_perm("administration.view_auditlog") and section in (None, "audit"):
        audit = audit_query(request)
        context["audit"] = Paginator(audit, 25).get_page(request.GET.get("audit_page"))
        if section == "audit":
            from administration.content import site_settings

            week_ago = timezone.now() - timedelta(days=7)
            settings_obj = site_settings(request)
            audit_summary = AuditLog.objects.aggregate(
                failed_total=Count("pk", filter=Q(action__icontains="Failed administrator sign-in")),
                failed_7d=Count(
                    "pk",
                    filter=Q(action__icontains="Failed administrator sign-in", created_at__gte=week_ago),
                ),
            )
            staff_summary = User.objects.filter(is_active=True).aggregate(
                staff_count=Count("pk", filter=Q(is_staff=True)),
                superuser_count=Count("pk", filter=Q(is_superuser=True)),
            )
            context["security_summary"] = {
                "failed_logins_7d": audit_summary["failed_7d"],
                "failed_logins_total": audit_summary["failed_total"],
                "staff_count": staff_summary["staff_count"],
                "superuser_count": staff_summary["superuser_count"],
                "maintenance_on": bool(settings_obj and settings_obj.maintenance),
            }
            if user.is_superuser:
                context["active_sessions"] = _active_sessions_summary(request)

    if not section:
        alerts = []
        if user.has_perm("administration.view_supportticket"):
            ticket_stats = overview_stats["tickets"] if overview_stats else SupportTicket.objects.aggregate(
                unread=Count("pk", filter=Q(is_read=False)),
                open=Count("pk", filter=Q(resolved=False)),
            )
            unread = ticket_stats["unread"]
            open_tickets = ticket_stats["open"]
            if unread:
                alerts.append({
                    "level": "pending",
                    "text": f"{unread} unread support enquir{'y' if unread == 1 else 'ies'}",
                    "url": reverse("admin-support") + "?ticket_state=unread",
                })
            if open_tickets:
                alerts.append({
                    "level": "upcoming",
                    "text": f"{open_tickets} open enquir{'y' if open_tickets == 1 else 'ies'} awaiting resolution",
                    "url": reverse("admin-support") + "?ticket_state=open",
                })
        if user.has_perm("administration.view_jobrun"):
            failed_jobs = sum(1 for job in jobs_list if job.failures > 0) if jobs_list is not None else JobRun.objects.filter(failures__gt=0).count()
            if failed_jobs:
                alerts.append({
                    "level": "missed",
                    "text": f"{failed_jobs} background job(s) recorded failures",
                    "url": reverse("admin-jobs"),
                })
        if user.has_perm("administration.view_announcement"):
            drafts = Announcement.objects.filter(published=False).count()
            if drafts:
                alerts.append({
                    "level": "skipped",
                    "text": f"{drafts} unpublished announcement draft(s)",
                    "url": reverse("admin-announcements"),
                })
        if user.has_perm("administration.view_sitecontent"):
            draft_content = (
                overview_stats["content"]["draft_count"]
                if overview_stats
                else SiteContent.objects.filter(published=False).count()
            )
            if draft_content:
                alerts.append({
                    "level": "pending",
                    "text": f"{draft_content} unpublished website content item(s)",
                    "url": reverse("admin-content") + "?published=0",
                })
        if user.has_perm("administration.view_emaillog"):
            failed_emails = EmailLog.objects.filter(status=EmailLog.Status.FAILED).count()
            if failed_emails:
                alerts.append({
                    "level": "missed",
                    "text": f"{failed_emails} failed email delivery log(s)",
                    "url": reverse("admin-emails") + "?status=failed",
                })
        context["admin_notifications"] = alerts
    return context


SECTION_PAGES = {
    "accounts": ("accounts.view_user", "User management"),
    "support": ("administration.view_supportticket", "Support tickets"),
    "announcements": ("administration.view_announcement", "Announcements"),
    "jobs": ("administration.view_jobrun", "Reminder activity and jobs"),
    "audit": ("administration.view_auditlog", "Security and audit log"),
}


@staff_required
def dashboard(request, section=None):
    if section:
        permission, title = SECTION_PAGES[section]
        require_permission(request, permission)
    else:
        title = "Admin Dashboard"
    context = dashboard_context(request, section=section)
    context.update(section=section, page_title=title)
    return render(request, "administration/dashboard.html", context)


def return_to(section, request=None):
    if request and request.POST.get("return") == "section":
        return redirect(f"admin-{section}")
    return redirect(reverse("admin-dashboard") + "#" + section)


@staff_required
@require_GET
def audit_export(request):
    require_permission(request, "administration.view_auditlog")
    from administration.management_views import safe_cell

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="audit-log.csv"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    writer = csv.writer(response)
    writer.writerow(["Timestamp", "Actor", "Action"])
    for entry in audit_query(request).iterator():
        writer.writerow([
            safe_cell(entry.created_at.isoformat()),
            safe_cell(entry.actor.email if entry.actor else "System or deleted account"),
            safe_cell(entry.action),
        ])
    AuditLog.objects.create(actor=request.user, action="Exported security audit log CSV")
    return response


@staff_required
@require_POST
def session_revoke(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    target_key = request.POST.get("session_key", "").strip()
    if not target_key or target_key == request.session.session_key:
        messages.error(request, "You cannot revoke your own active administrator session here.")
        return redirect("admin-audit")
    deleted, _ = Session.objects.filter(session_key=target_key).delete()
    if deleted:
        AuditLog.objects.create(actor=request.user, action=f"Revoked active session {target_key[:8]}...")
        messages.success(request, "Selected session terminated.")
    else:
        messages.info(request, "Session already expired or not found.")
    return redirect("admin-audit")


@staff_required
@require_GET
def system_monitoring(request):
    require_permission(request, "administration.view_jobrun")
    # Database latency probe
    db_ok = False
    db_ms = None
    t0 = pytime.perf_counter()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            db_ok = cursor.fetchone() == (1,)
        db_ms = round((pytime.perf_counter() - t0) * 1000, 2)
    except DatabaseError:
        db_ok = False

    # Cache probe
    cache_ok = False
    cache_ms = None
    t1 = pytime.perf_counter()
    try:
        probe_key = "monitoring:health_probe"
        cache.set(probe_key, "ok", timeout=15)
        cache_ok = cache.get(probe_key) == "ok"
        cache.delete(probe_key)
        cache_ms = round((pytime.perf_counter() - t1) * 1000, 2)
    except Exception:
        cache_ok = False

    # Storage usage
    media_root = Path(settings.MEDIA_ROOT)
    media_root.mkdir(parents=True, exist_ok=True)
    disk = shutil.disk_usage(media_root)
    media_files = sum(1 for p in media_root.rglob("*") if p.is_file())
    media_bytes = sum(p.stat().st_size for p in media_root.rglob("*") if p.is_file())

    backup_root = (
        Path(getattr(settings, "BACKUP_DIR")).resolve()
        if getattr(settings, "BACKUP_DIR", None)
        else (Path(tempfile.gettempdir()) / "medicine-timing-backups").resolve()
    )
    backup_files = sum(1 for p in backup_root.glob("*.json")) if backup_root.exists() else 0

    site_cfg = SiteSettings.objects.filter(pk=1).first()
    context = {
        "app_status": {
            "mode": "Maintenance" if (site_cfg and site_cfg.maintenance) else "Operational",
            "debug": settings.DEBUG,
            "python_version": f"{sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}",
            "django_version": django.get_version(),
            "api_throttle": settings.REST_FRAMEWORK.get("DEFAULT_THROTTLE_RATES", {}).get("user", "default"),
        },
        "db": {"available": db_ok, "vendor": connection.vendor, "latency_ms": db_ms},
        "cache": {
            "available": cache_ok,
            "backend": settings.CACHES["default"]["BACKEND"].rsplit(".", 1)[-1],
            "latency_ms": cache_ms,
        },
        "storage": {
            "total_gb": round(disk.total / (1024**3), 2),
            "used_gb": round(disk.used / (1024**3), 2),
            "free_gb": round(disk.free / (1024**3), 2),
            "media_files": media_files,
            "media_bytes": media_bytes,
            "backup_files": backup_files,
        },
        "failed_jobs": JobRun.objects.filter(failures__gt=0).order_by("-updated_at")[:10],
        "failed_emails": EmailLog.objects.filter(status=EmailLog.Status.FAILED)[:10],
        "recent_failed_logins": AuditLog.objects.filter(action__icontains="Failed administrator sign-in")[:10],
    }
    return render(request, "administration/monitoring.html", context)


@staff_required
@require_POST
@transaction.atomic
def account_status(request, pk):
    require_permission(request, "accounts.change_user")
    value = request.POST.get("active")
    if value not in {"0", "1"}:
        return HttpResponseBadRequest("Choose a valid account status.")
    account = get_object_or_404(User.objects.select_for_update(), pk=pk)
    if account.is_staff or account.is_superuser or account == request.user:
        raise PermissionDenied
    active = value == "1"
    if account.is_active != active:
        account.is_active = active
        account.save(update_fields=["is_active"])
        action = "Enabled" if active else "Disabled"
        AuditLog.objects.create(actor=request.user, action=f"{action} account {account.pk}")
        messages.success(request, f"{action} account.")
    if request.POST.get("return") == "detail":
        return redirect("admin-account-detail", pk=pk)
    return return_to("accounts", request)


@staff_required
@require_POST
@transaction.atomic
def ticket_status(request, pk):
    require_permission(request, "administration.change_supportticket")
    value = request.POST.get("resolved")
    if value not in {"0", "1"}:
        return HttpResponseBadRequest("Choose a valid ticket status.")
    ticket = get_object_or_404(SupportTicket.objects.select_for_update(), pk=pk)
    resolved = value == "1"
    if ticket.resolved != resolved:
        ticket.resolved = resolved
        ticket.status = SupportTicket.Status.RESOLVED if resolved else SupportTicket.Status.OPEN
        ticket.save(update_fields=["resolved", "status", "updated_at"])
        action = "Resolved" if resolved else "Reopened"
        AuditLog.objects.create(actor=request.user, action=f"{action} support ticket {ticket.pk}")
        messages.success(request, f"{action} support ticket.")
    return return_to("support", request)


@staff_required
@require_POST
@transaction.atomic
def announcement_create(request):
    require_permission(request, "administration.add_announcement")
    form = AnnouncementForm(request.POST)
    section = "announcements" if request.POST.get("return") == "section" else None
    if not form.is_valid():
        context = dashboard_context(request, section=section)
        context["announcement_form"] = form
        context["section"] = section
        context["page_title"] = SECTION_PAGES[section][1] if section else "Admin Dashboard"
        messages.error(request, "Check the announcement fields.")
        return render(request, "administration/dashboard.html", context, status=400)
    draft = form.save()
    AuditLog.objects.create(actor=request.user, action=f"Created announcement draft {draft.pk}")
    messages.success(request, "Announcement draft saved.")
    return return_to("announcements", request)


@staff_required
@require_POST
@transaction.atomic
def announcement_publish(request, pk):
    require_permission(request, "administration.change_announcement")
    announcement = get_object_or_404(Announcement.objects.select_for_update(), pk=pk)
    if not announcement.published:
        announcement.published = True
        announcement.save(update_fields=["published", "updated_at"])
        AuditLog.objects.create(actor=request.user, action=f"Published announcement {announcement.pk}")
        messages.success(
            request,
            "Announcement published. It will appear in notification centers after the next reconciliation.",
        )
    return return_to("announcements", request)
