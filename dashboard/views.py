from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import F
from django.shortcuts import render
from django.utils import timezone

from appointments.models import Appointment
from appointments.services import ACTIVE
from inventory.models import Inventory
from notifications.models import Notification
from reminders.models import Reminder

@login_required
def index(request):
    today = timezone.localdate()
    now = timezone.now()
    events = Reminder.objects.filter(medicine__user=request.user).exclude(status="cancelled").select_related("medicine","log")
    today_items = list(events.filter(scheduled__date=today))
    taken = sum(1 for item in today_items if item.status == "taken")
    missed = sum(1 for item in today_items if item.status == "missed")
    skipped = sum(1 for item in today_items if item.status == "skipped")
    week = list(events.filter(scheduled__date__gte=today-timedelta(days=6), scheduled__lte=now).select_related(None).only("scheduled", "status"))
    labels = [today-timedelta(days=i) for i in range(6,-1,-1)]
    chart = {"labels":[day.strftime("%a") for day in labels], "datasets":[
        {"label":label, "data":[sum(timezone.localtime(e.scheduled).date()==day and e.status==status for e in week)
                                for day in labels], "backgroundColor":color}
        for status,label,color in [("taken","Taken","#059669"),("missed","Missed","#fb7185"),("skipped","Skipped","#fbbf24")]
    ]}
    return render(request, "dashboard/index.html", {
        "now":now,"today_items":today_items,"chart":chart,
        "counts":[("Scheduled today",len(today_items)),("Taken",taken),
                  ("Missed",missed),("Skipped",skipped)],
        "upcoming":Reminder.objects.filter(medicine__user=request.user,status__in=["upcoming","pending"],due__gt=now).select_related("medicine").order_by("due")[:5],
        "history":events.filter(scheduled__date__gte=today.replace(day=1),status__in=["taken","missed","skipped"]).order_by("-scheduled")[:8],
        "appointments":Appointment.objects.filter(user=request.user,at__gte=now,status__in=ACTIVE).select_related("doctor").order_by("at")[:5],
        "refills":Inventory.objects.filter(medicine__user=request.user,medicine__archived=False,
                                           remaining__lte=F("threshold")).select_related("medicine")[:5],
        "notifications":Notification.objects.filter(user=request.user,dismissed=False)[:5],
    })
