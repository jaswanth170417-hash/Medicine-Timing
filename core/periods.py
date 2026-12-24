"""Local calendar boundaries for indexed timestamp queries."""
from datetime import date, datetime, time, timedelta

from django.utils import timezone


def midnight(day):
    return timezone.make_aware(datetime.combine(day, time.min))


def scheduled_between(rows, start, end):
    if start and start != date.min:
        rows = rows.filter(scheduled__gte=midnight(start))
    if end and end != date.max:
        rows = rows.filter(scheduled__lt=midnight(end + timedelta(days=1)))
    return rows
