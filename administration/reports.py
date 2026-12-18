import csv
from datetime import datetime, time, timedelta
from io import BytesIO

from django.db import DatabaseError, connection
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from accounts.models import User
from administration.models import Announcement, AuditLog, SupportTicket
from administration.views import require_permission, staff_required
from notifications.models import Notification


PERIODS = {"daily": 1, "weekly": 7, "monthly": 30}
HEADERS = ("Date", "Registrations", "Enquiries", "Notifications", "Published content created", "Audit events")


def activity_rows(period):
    today = timezone.localdate()
    first_day = today - timedelta(days=PERIODS[period] - 1)
    start = timezone.make_aware(datetime.combine(first_day, time.min))
    end = timezone.make_aware(datetime.combine(today + timedelta(days=1), time.min))
    sources = ((User.objects.all(), "date_joined"), (SupportTicket.objects.all(), "created_at"),
               (Notification.objects.all(), "created_at"), (Announcement.objects.filter(published=True), "created_at"),
               (AuditLog.objects.all(), "created_at"))
    series = []
    for query, field in sources:
        series.append(dict(query.filter(**{f"{field}__gte":start, f"{field}__lt":end})
                           .order_by().annotate(day=TruncDate(field)).values("day")
                           .annotate(total=Count("pk")).values_list("day", "total")))
    days = [first_day + timedelta(days=i) for i in range(PERIODS[period])]
    return [(day.isoformat(), *(counts.get(day, 0) for counts in series)) for day in days]


@staff_required
@require_GET
def analytics(request):
    require_permission(request, "administration.view_jobrun")
    period = request.GET.get("period", "weekly")
    if period not in PERIODS:
        return HttpResponse("Unknown report period.", status=400)
    rows = activity_rows(period)
    output = request.GET.get("format")
    if output is None:
        chart = {
            "labels":[row[0] for row in rows],
            "datasets":[{"label":HEADERS[i], "data":[row[i] for row in rows], "borderColor":color}
                        for i, color in enumerate(("#1769AA", "#047F7C", "#9333EA"), start=1)],
        }
        return render(request, "administration/analytics.html", {
            "headers":HEADERS, "rows":rows, "chart":chart, "period":period,
        })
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
            table = Table([[Paragraph(str(cell), styles["BodyText"]) for cell in HEADERS], *rows],
                          colWidths=[84, 78, 67, 79, 98, 62], repeatRows=1)
            table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf4ff")),
                                       ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f9fc")])]))
            SimpleDocTemplate(buffer, pagesize=A4, leftMargin=60, rightMargin=60).build(
                [Paragraph("Medicine-Timing activity", styles["Title"]), table])
            content_type = "application/pdf"
        response = HttpResponse(buffer.getvalue(), content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    AuditLog.objects.create(actor=request.user, action=f"Exported {period} activity as {output}")
    return response


@staff_required
@require_GET
def database_status(request):
    if not request.user.is_superuser:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            available = cursor.fetchone() == (1,)
    except DatabaseError:
        available = False
    return render(request, "administration/database.html", {
        "available":available, "vendor":connection.vendor,
    }, status=200 if available else 503)
