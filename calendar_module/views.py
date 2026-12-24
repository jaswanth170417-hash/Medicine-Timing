import calendar
from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date

from appointments.models import Appointment
from notifications.models import Notification
from reminders.models import Reminder
from core.periods import midnight

@login_required
def index(request):
    mode = request.GET.get("view", "month")
    if mode not in {"day","week","month"}:
        mode = "month"
    try:
        day = parse_date(request.GET.get("date", "")) or timezone.localdate()
        if day.year < 1901 or day.year > 2099:
            day = timezone.localdate()
    except ValueError:
        day = timezone.localdate()
    if mode == "month":
        start = day.replace(day=1)
        next_day = start + timedelta(days=calendar.monthrange(day.year,day.month)[1])
        prev_day = start - timedelta(days=1)
        # Only the Monday-first date grid is shared. Bump v1 if the week layout changes.
        days = cache.get_or_set(
            f"month-grid:v1:{start.isoformat()}",
            lambda: [d for week in calendar.Calendar().monthdatescalendar(day.year,day.month) for d in week],
            timeout=86400,
        )
    else:
        step = 7 if mode == "week" else 1
        start = day-timedelta(days=day.weekday()) if mode == "week" else day
        days = [start+timedelta(days=i) for i in range(step)]
        prev_day, next_day = start-timedelta(days=step), start+timedelta(days=step)
    events = {d:[] for d in days}
    ranges = {"__gte": midnight(days[0]), "__lt": midnight(days[-1] + timedelta(days=1))}
    models = [
        (Reminder.objects.filter(medicine__user=request.user).exclude(status="cancelled").select_related("medicine"),
         "scheduled","reminder-detail",lambda e: e.medicine.name,lambda e:e.status),
        (Appointment.objects.filter(user=request.user).select_related("doctor"),"at","appointment-detail",
         lambda e:e.doctor.name,lambda e:{"missed":"missed","completed":"taken","cancelled":"cancelled"}.get(e.status,"appointment")),
        (Notification.objects.filter(user=request.user,kind="refill"),"created_at",None,lambda e:e.title,lambda e:"refill"),
    ]
    for query, field, route, label, style in models:
        for event in query.filter(**{field + key: value for key,value in ranges.items()}).iterator(chunk_size=500):
            at = timezone.localtime(getattr(event, field))
            events[at.date()].append((at,label(event),reverse(route,args=[event.pk]) if route else reverse("inventory"),style(event)))
    return render(request, "calendar/index.html", {"mode":mode,"day":day,"previous":prev_day,"next":next_day,
                                                   "events":[(d,sorted(entries)) for d,entries in events.items()]})
