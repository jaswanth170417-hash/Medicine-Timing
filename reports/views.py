import csv
from collections import Counter
from datetime import timedelta
from io import BytesIO
from html import escape

from django import forms
from django.core.paginator import Paginator
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render, redirect
from django.contrib import messages
from django.views.decorators.http import require_POST
from django.utils.http import content_disposition_header
from django.utils import timezone
from reportlab.graphics.charts.barcharts import VerticalBarChart
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer

from appointments.models import Appointment, Doctor
from core.storage import serve
from inventory.models import Inventory
from medicines.models import Medicine
from reminders.models import Reminder
from reports.protection import seal, unseal
from reports.models import GeneratedReport, UploadedReport
from reports.forms import ReportUploadForm

class Filters(forms.Form):
    period = forms.ChoiceField(choices=[("daily","Today"),("weekly","Last seven days"),("monthly","This month"),("custom","Custom")],
                               required=False, initial="monthly")
    start = forms.DateField(required=False, widget=forms.DateInput(attrs={"type":"date"}))
    end = forms.DateField(required=False, widget=forms.DateInput(attrs={"type":"date"}))
    module = forms.ChoiceField(choices=[("combined","Combined"),("medicine","Medication history"),("appointment","Appointments"),
                                       ("inventory","Inventory"),("upcoming","Upcoming appointments"),("followup","Follow-ups")],
                               required=False)
    medicine = forms.ModelChoiceField(queryset=Medicine.objects.none(), required=False)
    doctor = forms.ModelChoiceField(queryset=Doctor.objects.none(), required=False)
    status = forms.ChoiceField(choices=[("", "Any status")] + list(dict(Reminder.Status.choices+Appointment.Status.choices).items()),
                               required=False)

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["medicine"].queryset = Medicine.objects.filter(user=user).order_by("name")
        self.fields["doctor"].queryset = Doctor.objects.filter(user=user).order_by("name")
        self.fields["doctor"].label_from_instance = lambda doctor: f"{doctor.name} · {doctor.clinic}" if doctor.clinic else doctor.name

    def clean(self):
        data = super().clean()
        today = timezone.localdate()
        period = data.get("period") or "monthly"
        if period == "custom":
            if not data.get("start") or not data.get("end"):
                raise forms.ValidationError("Enter both dates for a custom report.")
        else:
            data["start"] = {"daily":today,"weekly":today-timedelta(days=6),"monthly":today.replace(day=1)}[period]
            data["end"] = today + timedelta(days=35) if data.get("module") == "upcoming" else today
        if data["end"] < data["start"] or (data["end"] - data["start"]).days > 366:
            raise forms.ValidationError("Choose a date range from 1 to 367 days.")
        return data

def label_time(value):
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M %Z")

def collect(user, filters):
    dates = (filters["start"],filters["end"])
    events = Reminder.objects.filter(medicine__user=user,scheduled__date__range=dates).select_related("medicine")
    visits = Appointment.objects.filter(user=user,at__date__range=dates).select_related("doctor")
    stock = Inventory.objects.filter(medicine__user=user).select_related("medicine")
    if filters["medicine"]:
        events = events.filter(medicine=filters["medicine"])
        stock = stock.filter(medicine=filters["medicine"])
    if filters["doctor"]:
        visits = visits.filter(doctor=filters["doctor"])
    status, module = filters["status"], filters["module"] or "combined"
    if status:
        events, visits = events.filter(status=status), visits.filter(status=status)
    if module == "upcoming":
        visits = visits.filter(at__gte=timezone.now(),status__in=["scheduled","rescheduled"])
    if module == "followup":
        visits = visits.filter(kind="followup")
    events = list(events) if module in {"combined","medicine"} else []
    visits = list(visits.order_by("at")) if module in {"combined","appointment","followup","upcoming"} else []
    stock = list(stock) if module in {"combined","inventory"} else []
    rows = [("Medication",label_time(e.scheduled),e.medicine.name,e.get_status_display(),e.dosage) for e in events]
    rows += [("Appointment",label_time(a.at),a.doctor.name,a.get_status_display(),a.get_kind_display()) for a in visits]
    rows += [("Inventory","Current",i.medicine.name,str(i.remaining),f"Initial {i.initial}, threshold {i.threshold}") for i in stock]
    if module == "combined":
        schedules = Medicine.objects.filter(user=user,archived=False).prefetch_related("schedules")
        if filters["medicine"]:
            schedules = schedules.filter(pk=filters["medicine"].pk)
        for medicine in schedules:
            rows.extend(("Schedule",s.time.strftime("%H:%M")+" "+s.zone,medicine.name,s.get_recurrence_display(),medicine.dosage)
                        for s in medicine.schedules.all())
        if not status:
            upcoming = Reminder.objects.filter(medicine__user=user,scheduled__gt=timezone.now(),scheduled__date__gt=dates[1],
                                                status="upcoming").select_related("medicine")
            if filters["medicine"]:
                upcoming = upcoming.filter(medicine=filters["medicine"])
            rows += [("Upcoming reminder",label_time(e.scheduled),e.medicine.name,e.get_status_display(),e.dosage)
                     for e in upcoming[:100]]
    elapsed = [e for e in events if e.scheduled <= timezone.now() and e.status != "cancelled"]
    med = Counter(e.status for e in elapsed)
    app = Counter(a.status for a in visits)
    daily = Counter(timezone.localtime(e.scheduled).date().isoformat() for e in elapsed if e.status == "taken")
    monthly = Counter(timezone.localtime(a.at).strftime("%Y-%m") for a in visits)
    charts = {
        "medication-status":{"title":"Medication status","type":"doughnut","labels":list(med),"values":list(med.values())},
        "taken-vs-missed":{"title":"Taken versus missed","type":"bar","labels":["Taken","Missed"],"values":[med["taken"],med["missed"]]},
        "medication-trend":{"title":"Medication trend","type":"line","labels":sorted(daily),"values":[daily[d] for d in sorted(daily)]},
        "appointment-status":{"title":"Appointment status","type":"doughnut","labels":list(app),"values":list(app.values())},
        "appointment-activity":{"title":"Monthly appointment activity","type":"bar","labels":sorted(monthly),"values":[monthly[d] for d in sorted(monthly)]},
    }
    return rows, charts, med, app, round(med["taken"]*100/len(elapsed),1) if elapsed else None

HEADERS = ("Record", "Date or time", "Name", "Status or balance", "Details")

def pdf(user, dates, rows, med, app, percent):
    output = BytesIO()
    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(output, title="Medicine-Timing | Personal healthcare report")
    name = getattr(getattr(user,"profile",None),"full_name",user.email)
    stamp = label_time(timezone.now())
    story = [
        Paragraph("Medicine-Timing",styles["Title"]),
        Paragraph("Personal healthcare report",styles["Heading2"]),
        Paragraph(escape(f"{name} | Generated {stamp} | {dates[0]} to {dates[1]}"),styles["BodyText"]),
        Paragraph("Medication responses are user-reported. Missed reminders can also be classified automatically.",styles["BodyText"]),
        Spacer(1,10),
        Paragraph(escape(f"Medication: {dict(med)} | Appointments: {dict(app)} | Taken: {percent if percent is not None else 'No elapsed reminders'}"),styles["BodyText"]),
    ]
    if med or app:
        counts = list(med.values()) + list(app.values())
        drawing = Drawing(440,150)
        chart = VerticalBarChart()
        chart.x,chart.y,chart.width,chart.height = 32,35,385,100
        chart.data = [counts]
        chart.bars[0].fillColor = colors.HexColor("#059669")
        chart.categoryAxis.categoryNames = list(med)+list(app)
        chart.categoryAxis.labels.fontSize = 6
        chart.valueAxis.valueMin = 0
        chart.valueAxis.valueStep = max(1,max(counts)//4)
        drawing.add(chart)
        story.append(drawing)
    values = [[Paragraph(escape(str(value)),styles["BodyText"]) for value in row] for row in [HEADERS,*rows]]
    table = LongTable(values,colWidths=[83,110,85,81,92],repeatRows=1)
    table.setStyle([("BACKGROUND",(0,0),(-1,0),colors.HexColor("#D1FAE5")),
                    ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.white,colors.HexColor("#F1F5F9")]),
                    ("VALIGN",(0,0),(-1,-1),"TOP")])
    story.append(table)
    def footer(canvas, document):
        canvas.setFont("Helvetica",9)
        canvas.drawRightString(520,36,f"Medicine-Timing  |  Page {document.page}")
    doc.build(story,onFirstPage=footer,onLaterPages=footer)
    return output.getvalue()

def spreadsheet_cell(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

@login_required
def index(request):
    upload_form = ReportUploadForm(request.POST, request.FILES) if request.method == "POST" and request.POST.get("action") == "upload" else ReportUploadForm()
    if upload_form.is_bound and upload_form.is_valid():
        file = upload_form.cleaned_data["file"]
        UploadedReport.objects.create(user=request.user, title=upload_form.cleaned_data["title"], filename=file.name[:180], content_type=file.safe_type, content=seal(file.read(), request.user.pk), size=file.size)
        messages.success(request, "Report uploaded privately to your account.")
        return redirect("reports")
    form = Filters(request.POST if request.method=="POST" else request.GET or None, user=request.user)
    query = {"upload_form":upload_form,"uploads":Paginator(UploadedReport.objects.filter(user=request.user).defer("content").order_by("-created_at","pk"), 20).get_page(request.GET.get("upload_page")),"form":form, "saved":Paginator(GeneratedReport.objects.filter(user=request.user).defer("content").order_by("-created_at","pk"), 20).get_page(request.GET.get("saved_page"))}
    if not form.is_bound or form.is_valid():
        data = form.cleaned_data if form.is_bound else {
            "start":timezone.localdate().replace(day=1),"end":timezone.localdate(),"status":"","module":"combined","medicine":None,"doctor":None}
        rows, charts, med, app, percent = collect(request.user,data)
        if request.method == "POST" and request.POST.get("download") == "pdf":
            payload = pdf(request.user,(data["start"],data["end"]),rows,med,app,percent)
            path = ""
            report = GeneratedReport.objects.create(user=request.user,path=path,content=seal(payload, request.user.pk),start=data["start"],end=data["end"])
            return private_file(payload, "application/pdf", "medicine-timing.pdf")
        if request.GET.get("download") == "csv":
            response = HttpResponse(content_type="text/csv; charset=utf-8")
            response["Content-Disposition"] = 'attachment; filename="medicine-timing.csv"'
            writer = csv.writer(response)
            writer.writerow(["Medication responses are user-reported."])
            writer.writerow(HEADERS)
            writer.writerows([spreadsheet_cell(str(cell)) for cell in row] for row in rows)
            return response
        query.update(rows=Paginator(rows, 20).get_page(request.GET.get("page")),charts=charts,percent=percent,headers=HEADERS)
    return render(request,"reports/index.html",query)

@login_required
def download(request, pk):
    item = get_object_or_404(GeneratedReport,user=request.user,pk=pk)
    if item.content is not None:
        return private_file(unseal(bytes(item.content), request.user.pk), "application/pdf", "medicine-timing.pdf")
    return serve("healthcare-reports",item.path,download=True)


def private_file(content, content_type, filename):
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = content_disposition_header(True, filename)
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response

@login_required
def uploaded_download(request, pk):
    item = get_object_or_404(UploadedReport, user=request.user, pk=pk)
    return private_file(unseal(bytes(item.content), request.user.pk), item.content_type, item.filename)

@login_required
@require_POST
def uploaded_delete(request, pk):
    item = get_object_or_404(UploadedReport.objects.only("pk"), user=request.user, pk=pk)
    item.delete()
    messages.success(request, "Uploaded report deleted.")
    return redirect("reports")
