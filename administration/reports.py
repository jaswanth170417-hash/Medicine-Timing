import csv
import hashlib
import json
import os
import tempfile
from datetime import date, datetime, time, timedelta
from io import BytesIO, StringIO
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.core import serializers
from django.core.management.color import no_style
from django.core.paginator import Paginator
from django.db import DatabaseError, connection, transaction
from django.db.models import Count, Q, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.http import Http404, HttpResponse
from django.utils.http import content_disposition_header
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from accounts.models import User
from administration.forms import BackupRestoreForm
from administration.backup_crypto import PREFIX, OVERHEAD, encrypt_json, decrypt_json
from administration.models import (
    Announcement,
    AuditLog,
    DailyVisit,
    DatabaseBackup,
    EmailLog,
    SiteContent,
    SupportTicket,
)
from administration.views import require_permission, staff_required
from appointments.models import Appointment
from medicines.models import Medicine
from notifications.models import Notification
from reminders.models import Reminder

PERIODS = {"daily": 1, "weekly": 7, "monthly": 30, "yearly": 365}
HEADERS = (
    "Date",
    "Registrations",
    "Enquiries",
    "Notifications",
    "Published content created",
    "Audit events",
    "Page views",
)

BACKUP_MODELS = [
    "accounts.user",
    "accounts.profile",
    "accounts.preferences",
    "accounts.verifiedcontact",
    "medicines.medicine",
    "medicines.schedule",
    "reminders.reminder",
    "reminders.medicationlog",
    "appointments.doctor",
    "appointments.appointment",
    "appointments.appointmentreminder",
    "inventory.inventory",
    "inventory.refill",
    "notifications.notification",
    "notifications.channelpreference",
    "administration.supportticket",
    "administration.ticketreply",
    "administration.announcement",
    "administration.sitecontent",
    "administration.sitesettings",
    "administration.emailtemplate",
    "administration.dailyvisit",
]
ALLOWED_BACKUP_MODELS = set(BACKUP_MODELS)


def _date_range_for(period, start_str=None, end_str=None):
    today = timezone.localdate()
    if start_str and end_str:
        start_day = date.fromisoformat(start_str)
        end_day = date.fromisoformat(end_str)
        if start_day > end_day or (end_day - start_day).days > 730:
            raise ValueError("Invalid date range.")
        return start_day, end_day
    if period == "yearly":
        month_start = today.replace(day=1)
        year = month_start.year
        month = month_start.month - 11
        if month <= 0:
            year -= 1
            month += 12
        return month_start.replace(year=year, month=month), today
    return today - timedelta(days=PERIODS[period] - 1), today


def activity_rows(period, start_day=None, end_day=None):
    if start_day is None or end_day is None:
        start_day, end_day = _date_range_for(period)

    if period == "yearly" and (end_day - start_day).days > 62:
        start = timezone.make_aware(datetime.combine(start_day, time.min))
        end = timezone.make_aware(datetime.combine(end_day + timedelta(days=1), time.min))
        sources = (
            (User.objects.all(), "date_joined"),
            (SupportTicket.objects.all(), "created_at"),
            (Notification.objects.all(), "created_at"),
            (Announcement.objects.filter(published=True), "created_at"),
            (AuditLog.objects.all(), "created_at"),
        )
        series = []
        for query, field in sources:
            raw = (
                query.filter(**{f"{field}__gte": start, f"{field}__lt": end})
                .order_by()
                .annotate(month=TruncMonth(field))
                .values("month")
                .annotate(total=Count("pk"))
                .values_list("month", "total")
            )
            series.append({m.date().replace(day=1): total for m, total in raw if m})
        visit_raw = (
            DailyVisit.objects.filter(day__gte=start_day, day__lte=end_day)
            .annotate(month=TruncMonth("day"))
            .values("month")
            .annotate(total=Sum("views"))
            .values_list("month", "total")
        )
        visit_map = {m.replace(day=1) if hasattr(m, "replace") else m: total or 0 for m, total in visit_raw if m}
        months = []
        cur = start_day.replace(day=1)
        limit = end_day.replace(day=1)
        while cur <= limit:
            months.append(cur)
            cur = cur.replace(year=cur.year + 1, month=1) if cur.month == 12 else cur.replace(month=cur.month + 1)
        return [
            (m.strftime("%Y-%m"), *(counts.get(m, 0) for counts in series), visit_map.get(m, 0))
            for m in months
        ]

    start = timezone.make_aware(datetime.combine(start_day, time.min))
    end = timezone.make_aware(datetime.combine(end_day + timedelta(days=1), time.min))
    sources = (
        (User.objects.all(), "date_joined"),
        (SupportTicket.objects.all(), "created_at"),
        (Notification.objects.all(), "created_at"),
        (Announcement.objects.filter(published=True), "created_at"),
        (AuditLog.objects.all(), "created_at"),
    )
    series = []
    for query, field in sources:
        series.append(
            dict(
                query.filter(**{f"{field}__gte": start, f"{field}__lt": end})
                .order_by()
                .annotate(day=TruncDate(field))
                .values("day")
                .annotate(total=Count("pk"))
                .values_list("day", "total")
            )
        )
    visit_map = dict(
        DailyVisit.objects.filter(day__gte=start_day, day__lte=end_day).values_list("day", "views")
    )
    num_days = (end_day - start_day).days + 1
    days = [start_day + timedelta(days=i) for i in range(num_days)]
    return [
        (day.isoformat(), *(counts.get(day, 0) for counts in series), visit_map.get(day, 0))
        for day in days
    ]


@staff_required
@require_GET
def analytics(request):
    require_permission(request, "administration.view_jobrun")
    period = request.GET.get("period", "weekly")
    if period not in PERIODS:
        return HttpResponse("Unknown report period.", status=400)
    start_str = request.GET.get("start", "").strip()
    end_str = request.GET.get("end", "").strip()
    try:
        start_day, end_day = _date_range_for(period, start_str or None, end_str or None)
    except ValueError:
        return HttpResponse("Invalid date range.", status=400)
    rows = activity_rows(period, start_day=start_day, end_day=end_day)
    output = request.GET.get("format")
    if output is None:
        chart = {
            "labels": [row[0] for row in rows],
            "datasets": [
                {"label": HEADERS[i], "data": [row[i] for row in rows], "borderColor": color}
                for i, color in ((1, "#1769AA"), (2, "#047F7C"), (3, "#9333EA"), (6, "#D97706"))
            ],
        }
        user_counts = User.objects.aggregate(
            total=Count("pk"),
            active=Count("pk", filter=Q(is_active=True)),
            disabled=Count("pk", filter=Q(is_active=False)),
            staff=Count("pk", filter=Q(is_staff=True)),
        )
        enquiry_counts = SupportTicket.objects.aggregate(
            total=Count("pk"),
            open=Count("pk", filter=Q(resolved=False)),
            resolved=Count("pk", filter=Q(resolved=True)),
            unread=Count("pk", filter=Q(is_read=False)),
        )
        site_content_counts = SiteContent.objects.aggregate(
            published_count=Count("pk", filter=Q(published=True)),
            draft_count=Count("pk", filter=Q(published=False)),
        )
        announcement_counts = Announcement.objects.aggregate(
            published_count=Count("pk", filter=Q(published=True)),
            draft_count=Count("pk", filter=Q(published=False)),
        )
        content_counts = {
            "published_content": site_content_counts["published_count"],
            "draft_content": site_content_counts["draft_count"],
            "published_announcements": announcement_counts["published_count"],
            "draft_announcements": announcement_counts["draft_count"],
        }
        visit_counts = DailyVisit.objects.filter(day__gte=start_day, day__lte=end_day).aggregate(
            views=Sum("views"), unique=Sum("unique_visitors")
        )
        breakdown_charts = {
            "admin-user-breakdown": {
                "type": "doughnut",
                "title": "Accounts",
                "labels": ["Active members", "Disabled", "Staff"],
                "values": [
                    max(user_counts["active"] - user_counts["staff"], 0),
                    user_counts["disabled"],
                    user_counts["staff"],
                ],
            },
            "admin-enquiry-breakdown": {
                "type": "doughnut",
                "title": "Enquiries",
                "labels": ["Open", "Resolved", "Unread"],
                "values": [
                    enquiry_counts["open"],
                    enquiry_counts["resolved"],
                    enquiry_counts["unread"],
                ],
            },
        }
        return render(
            request,
            "administration/analytics.html",
            {
                "headers": HEADERS,
                "rows": rows,
                "chart": chart,
                "period": period,
                "start_date": start_day.isoformat(),
                "end_date": end_day.isoformat(),
                "user_counts": user_counts,
                "enquiry_counts": enquiry_counts,
                "content_counts": content_counts,
                "visit_counts": {"views": visit_counts["views"] or 0, "unique": visit_counts["unique"] or 0},
                "breakdown_charts": breakdown_charts,
            },
        )
    if output not in {"csv", "xlsx", "pdf"}:
        return HttpResponse("Unknown export format.", status=400)
    filename = f"activity-{period}.{output}"
    if output == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        csv.writer(response).writerows([HEADERS, *rows])
    else:
        buffer = BytesIO()
        if output == "xlsx":
            workbook = Workbook(write_only=True)
            sheet = workbook.create_sheet("Activity")
            for row in (HEADERS, *rows):
                sheet.append(row)
            workbook.save(buffer)
            content_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        else:
            styles = getSampleStyleSheet()
            table = Table(
                [[Paragraph(str(cell), styles["BodyText"]) for cell in HEADERS], *rows],
                colWidths=[76, 76, 65, 76, 94, 64, 65],
                repeatRows=1,
            )
            table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf4ff")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f9fc")]),
                    ]
                )
            )
            SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=40, rightMargin=40).build(
                [Paragraph("Medicine-Timing activity", styles["Title"]), table]
            )
            content_type = "application/pdf"
        response = HttpResponse(buffer.getvalue(), content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    AuditLog.objects.create(actor=request.user, action=f"Exported {period} activity as {output}")
    return response


def _backup_directory():
    configured = getattr(settings, "BACKUP_DIR", None)
    if configured:
        root = Path(configured).resolve()
    else:
        root = (Path(tempfile.gettempdir()) / "medicine-timing-backups").resolve()
    served = [Path(p).resolve() for p in (settings.BASE_DIR, settings.MEDIA_ROOT, settings.STATIC_ROOT) if p]
    if any(root.is_relative_to(p) for p in served):
        raise PermissionDenied("Choose a private backup directory outside served paths.")
    root.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(root, 0o700)
    except OSError:
        pass
    return root


def _database_snapshot_json():
    buf = StringIO()
    call_command("dumpdata", *BACKUP_MODELS, format="json", indent=2, stdout=buf)
    payload = buf.getvalue().encode("utf-8")
    parsed = json.loads(payload)
    return payload, len(parsed)


RECORD_EXPLORER_MODELS = {
    "users": ("Users", User, ("username", "email", "is_active", "is_staff", "date_joined")),
    "tickets": ("Support Enquiries", SupportTicket, ("email", "subject", "category", "status", "created_at")),
    "content": ("Website Content", SiteContent, ("kind", "title", "page", "published", "created_at")),
    "announcements": ("Announcements", Announcement, ("title", "published", "created_at")),
    "emails": ("Email Logs", EmailLog, ("recipient", "subject", "status", "created_at")),
    "audit": ("Audit Logs", AuditLog, ("actor__email", "action", "created_at")),
}


def _explorer_queryset(model_key, query):
    label, model_cls, fields = RECORD_EXPLORER_MODELS[model_key]
    qs = model_cls.objects.all()
    if query:
        q_filter = Q()
        for f in fields:
            if not f.startswith("is_") and f not in {"published", "created_at", "date_joined"}:
                q_filter |= Q(**{f"{f}__icontains": query})
        if q_filter:
            qs = qs.filter(q_filter)
    order_field = "-date_joined" if model_key == "users" else "-created_at"
    return label, fields, qs.order_by(order_field, "-pk")


def _database_context(available, request, restore_form=None, preflight=None):
    table_counts = [
        ("User accounts", User.objects.count()),
        ("Medicines", Medicine.objects.count()),
        ("Reminders", Reminder.objects.count()),
        ("Appointments", Appointment.objects.count()),
        ("Notifications", Notification.objects.count()),
        ("Support enquiries", SupportTicket.objects.count()),
        ("Email logs", EmailLog.objects.count()),
        ("Website content", SiteContent.objects.count()),
        ("Audit events", AuditLog.objects.count()),
    ]
    model_key = request.GET.get("model", "users")
    if model_key not in RECORD_EXPLORER_MODELS:
        model_key = "users"
    rec_q = request.GET.get("rec_q", "").strip()[:120]
    label, fields, qs = _explorer_queryset(model_key, rec_q)
    page_obj = Paginator(qs.values_list(*fields), 20).get_page(request.GET.get("rec_page"))
    return {
        "available": available,
        "vendor": connection.vendor,
        "table_counts": table_counts,
        "backups": DatabaseBackup.objects.select_related("created_by")[:20],
        "restore_form": restore_form or BackupRestoreForm(),
        "preflight": preflight,
        "explorer_models": [(k, v[0]) for k, v in RECORD_EXPLORER_MODELS.items()],
        "selected_model": model_key,
        "selected_label": label,
        "explorer_headers": [f.replace("__", " ").replace("_", " ").title() for f in fields],
        "explorer_rows": page_obj,
        "rec_q": rec_q,
    }


def _check_connection():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            return cursor.fetchone() == (1,)
    except DatabaseError:
        return False


def _validate_backup_payload(raw_bytes):
    if len(raw_bytes) > 5 * 1024 * 1024:
        raise ValueError("Backup file exceeds the 5 MB upload limit.")
    try:
        records = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ValueError("Invalid JSON backup file.") from None
    if not isinstance(records, list):
        raise ValueError("Backup payload must be a JSON array of model records.")
    model_counts = {}
    for entry in records:
        if not isinstance(entry, dict) or not {"model", "pk", "fields"}.issubset(entry.keys()):
            raise ValueError("Backup contains malformed fixture records.")
        model_name = str(entry["model"]).lower()
        if model_name not in ALLOWED_BACKUP_MODELS:
            raise ValueError(f"Unsupported or restricted model in backup: {model_name}")
        model_counts[model_name] = model_counts.get(model_name, 0) + 1
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    return records, model_counts, checksum


@staff_required
@require_GET
def database_status(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    available = _check_connection()
    return render(
        request,
        "administration/database.html",
        _database_context(available, request),
        status=200 if available else 503,
    )


@staff_required
@require_GET
def database_records_export(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    from administration.management_views import safe_cell

    model_key = request.GET.get("model", "users")
    if model_key not in RECORD_EXPLORER_MODELS:
        return HttpResponse("Unknown model.", status=400)
    fmt = request.GET.get("format", "csv").lower()
    if fmt not in {"csv", "xlsx"}:
        return HttpResponse("Unknown format.", status=400)
    rec_q = request.GET.get("rec_q", "").strip()[:120]
    label, fields, qs = _explorer_queryset(model_key, rec_q)
    headers = [f.replace("__", " ").replace("_", " ").title() for f in fields]
    rows = [[safe_cell(val if val is not None else "") for val in row] for row in qs.values_list(*fields).iterator()]

    if fmt == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        writer = csv.writer(response)
        writer.writerow(headers)
        writer.writerows(rows)
    else:
        buf = BytesIO()
        wb = Workbook(write_only=True)
        ws = wb.create_sheet(label[:30])
        ws.append(headers)
        for r in rows:
            ws.append(r)
        wb.save(buf)
        response = HttpResponse(
            buf.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    response["Content-Disposition"] = f'attachment; filename="{model_key}-records.{fmt}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    AuditLog.objects.create(actor=request.user, action=f"Exported {model_key} records as {fmt}")
    return response


@staff_required
@require_POST
@transaction.atomic
def database_backup_create(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    payload, record_count = _database_snapshot_json()
    try:
        payload = encrypt_json(payload)
    except ValueError:
        return HttpResponse("Encrypted backup configuration is unavailable.", status=503)
    checksum = hashlib.sha256(payload).hexdigest()
    stamp = timezone.now().strftime("%Y%m%dT%H%M%S")
    backup_dir = _backup_directory()
    filename = f"medicine-timing-backup-{stamp}.mtbackup"
    target = (backup_dir / filename).resolve()
    if not target.is_relative_to(backup_dir):
        raise PermissionDenied
    with tempfile.NamedTemporaryFile(dir=backup_dir, prefix=".pending-", delete=False) as scratch:
        scratch.write(payload)
        staged = Path(scratch.name)
    staged.replace(target)
    DatabaseBackup.objects.create(
        created_by=request.user,
        filename=filename,
        engine=connection.vendor,
        size_bytes=len(payload),
        checksum=checksum,
        record_count=record_count,
        status="completed",
        file_path=str(target),
        notes="Authenticated encrypted application snapshot",
    )
    AuditLog.objects.create(actor=request.user, action=f"Created database backup {filename} ({record_count} records)")
    messages.success(request, f"Backup created: {filename} ({record_count} records).")
    return redirect("admin-database")


@staff_required
@require_GET
def database_backup_download(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    backup = get_object_or_404(DatabaseBackup, pk=pk)
    if not backup.file_path:
        raise Http404
    backup_dir = _backup_directory()
    target = Path(backup.file_path).resolve()
    if not target.is_relative_to(backup_dir) or not target.is_file():
        raise Http404
    payload = target.read_bytes()
    if hashlib.sha256(payload).hexdigest() != backup.checksum:
        return HttpResponse("Backup checksum verification failed.", status=409)
    try:
        if payload.startswith(PREFIX):
            decrypt_json(payload)  # verify authentication before releasing
        else:
            payload = encrypt_json(payload)  # legacy plaintext is never downloaded as plaintext
    except ValueError:
        return HttpResponse("Backup encryption or authentication failed.", status=503)
    response = HttpResponse(payload, content_type="application/octet-stream")
    response["Content-Disposition"] = content_disposition_header(True, Path(backup.filename).stem + ".mtbackup")
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    AuditLog.objects.create(actor=request.user, action=f"Downloaded database backup {backup.filename}")
    return response


@staff_required
@require_GET
def database_export(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    payload, record_count = _database_snapshot_json()
    stamp = timezone.now().strftime("%Y%m%dT%H%M%S")
    filename = f"medicine-timing-export-{stamp}.mtbackup"
    try:
        payload = encrypt_json(payload)
    except ValueError:
        return HttpResponse("Encrypted backup configuration is unavailable.", status=503)
    response = HttpResponse(payload, content_type="application/octet-stream")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    AuditLog.objects.create(actor=request.user, action=f"Exported application data JSON ({record_count} records)")
    return response


@staff_required
@require_POST
def database_restore(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    available = _check_connection()
    form = BackupRestoreForm(request.POST, request.FILES)
    mode = request.POST.get("mode", "verify")
    if mode not in {"verify", "restore"}:
        return HttpResponse("Unsupported restore mode.", status=400)

    raw_bytes = None
    source_name = ""
    expected_checksum = None
    if request.FILES.get("backup_file"):
        uploaded = request.FILES["backup_file"]
        source_name = uploaded.name
        if uploaded.size > 5 * 1024 * 1024 + OVERHEAD:
            return HttpResponse("Backup file exceeds the 5 MB restore limit.", status=400)
        raw_bytes = uploaded.read()
    elif request.POST.get("backup_id"):
        backup = get_object_or_404(DatabaseBackup, pk=request.POST["backup_id"])
        backup_dir = _backup_directory()
        target = Path(backup.file_path).resolve() if backup.file_path else None
        if not target or not target.is_relative_to(backup_dir) or not target.is_file():
            messages.error(request, "Selected backup file is no longer available on disk.")
            return redirect("admin-database")
        source_name = backup.filename
        expected_checksum = backup.checksum
        if target.stat().st_size > 5 * 1024 * 1024 + OVERHEAD:
            return HttpResponse("Backup file exceeds the 5 MB restore limit.", status=400)
        raw_bytes = target.read_bytes()
    else:
        messages.error(request, "Upload a backup JSON file or choose a backup from history.")
        return render(
            request,
            "administration/database.html",
            _database_context(available, request, form),
            status=400,
        )

    try:
        envelope_checksum = hashlib.sha256(raw_bytes).hexdigest()
        if raw_bytes.startswith(PREFIX):
            raw_bytes = decrypt_json(raw_bytes)
        records, model_counts, _ = _validate_backup_payload(raw_bytes)
        checksum = envelope_checksum
    except ValueError as exc:
        messages.error(request, str(exc))
        return render(
            request,
            "administration/database.html",
            _database_context(available, request, form),
            status=400,
        )

    if expected_checksum and checksum != expected_checksum:
        messages.error(request, "Backup checksum verification failed. Restore aborted.")
        return render(
            request,
            "administration/database.html",
            _database_context(available, request, form),
            status=400,
        )

    preflight = {
        "source": source_name,
        "total_records": len(records),
        "checksum": checksum,
        "models": sorted(model_counts.items()),
        "backup_id": request.POST.get("backup_id", ""),
    }

    if mode == "verify":
        AuditLog.objects.create(actor=request.user, action=f"Validated backup preflight for {source_name}")
        messages.success(
            request,
            f"Preflight check passed for {source_name} ({len(records)} records). No data was modified.",
        )
        return render(
            request,
            "administration/database.html",
            _database_context(available, request, form, preflight=preflight),
        )

    if not settings.BACKUP_ALLOW_WEB_RESTORE:
        return HttpResponse("Web restore is disabled in production. Use an approved isolated recovery drill.", status=403)
    password = request.POST.get("password", "")
    confirmation = request.POST.get("confirmation", "").strip()
    if not request.user.check_password(password) or confirmation != "RESTORE BACKUP":
        messages.error(request, "Enter your Super Admin password and type RESTORE BACKUP exactly.")
        return render(
            request,
            "administration/database.html",
            _database_context(available, request, form, preflight=preflight),
            status=400,
        )

    try:
        # Restore fixture records in memory; never create a decrypted backup file.
        using = connection.alias
        deferred = []
        restored_models = set()
        with transaction.atomic(using=using), connection.constraint_checks_disabled():
            for obj in serializers.deserialize("json", raw_bytes, handle_forward_references=True):
                obj.save(using=using)
                restored_models.add(type(obj.object))
                if obj.deferred_fields:
                    deferred.append(obj)
            for obj in deferred:
                obj.save_deferred_fields(using=using)
            connection.check_constraints()
            statements = connection.ops.sequence_reset_sql(no_style(), list(restored_models))
            with connection.cursor() as cursor:
                for statement in statements:
                    cursor.execute(statement)
        AuditLog.objects.create(
            actor=request.user,
            action=f"Executed guarded restore from {source_name} ({len(records)} records)",
        )
        messages.success(request, f"Restored {len(records)} records from {source_name}.")
        return redirect("admin-database")
    except Exception:
        messages.error(request, "Restore could not complete due to a data or constraint error. No changes were committed.")
        return render(
            request, "administration/database.html",
            _database_context(available, request, form, preflight=preflight), status=400,
        )
