from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, F, Q
from django.db.models.functions import TruncDate

from core.periods import midnight, scheduled_between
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
    today_items = list(scheduled_between(events, today, today).order_by("due"))
    taken = sum(1 for item in today_items if item.status == "taken")
    missed = sum(1 for item in today_items if item.status == "missed")
    skipped = sum(1 for item in today_items if item.status == "skipped")
    week_start = today - timedelta(days=6)
    month_start = today.replace(day=1)
    totals = (
        scheduled_between(events, min(week_start, month_start), today)
        .filter(status__in=["taken", "skipped", "missed"])
        .order_by().values("status", day=TruncDate("scheduled"))
        .annotate(total=Count("pk"), elapsed=Count("pk", filter=Q(scheduled__lte=now)))
    )
    week = {}
    month = dict.fromkeys(("taken", "missed", "skipped"), 0)
    for row in totals:
        if row["day"] >= week_start:
            week[row["day"], row["status"]] = row["elapsed"]
        if row["day"] >= month_start:
            month[row["status"]] += row["total"]
    labels = [today-timedelta(days=i) for i in range(6,-1,-1)]
    chart = {"labels":[day.strftime("%a") for day in labels], "datasets":[
        {"label":label, "data":[week.get((day, status), 0)
                                for day in labels], "backgroundColor":color}
        for status,label,color in [("taken","Taken","#208e7d"),("missed","Missed","#ff847c"),("skipped","Skipped","#d7a34f")]
    ]}
    return render(request, "dashboard/index.html", {
        "today": today,
        "days": [today + timedelta(days=i - today.weekday()) for i in range(7)],
        "taken_today": taken,
        "progress": round(100 * taken / len(today_items)) if today_items else 0,
        "undo_since":now - timedelta(seconds=60),"now":now,"today_items":today_items,"chart":chart,"month":month,
        "counts":[("Scheduled today",len(today_items)),("Taken",taken),
                  ("Missed",missed),("Skipped",skipped)],
        "upcoming":Reminder.objects.filter(medicine__user=request.user,status__in=["upcoming","pending"],due__gt=now).select_related("medicine", "log").order_by("due")[:5],
        "history":events.filter(scheduled__gte=midnight(today.replace(day=1)),status__in=["taken","missed","skipped"]).order_by("-scheduled")[:8],
        "appointments":Appointment.objects.filter(user=request.user,at__gte=now,status__in=ACTIVE).select_related("doctor").order_by("at")[:5],
        "refills":Inventory.objects.filter(medicine__user=request.user,medicine__archived=False,
                                           remaining__lte=F("threshold")).select_related("medicine")[:5],
        "notifications":Notification.objects.filter(user=request.user,dismissed=False)[:5],
    })
