"""Seed a disposable documentation database with explicitly fictional records."""
from datetime import timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from accounts.models import Preferences, Profile
from appointments.models import Appointment, Doctor
from appointments.services import update_alerts
from inventory.models import Inventory
from medicines.models import Medicine, Schedule
from notifications.services import notify
from reminders.models import MedicationLog, Reminder
from reminders.services import materialize

if not settings.DEBUG or Path(settings.DATABASES["default"]["NAME"]).name != "preview.sqlite3":
    raise RuntimeError("Use the disposable preview.sqlite3 database.")

now = timezone.now()
zone = ZoneInfo("Asia/Kolkata")
today = now.astimezone(zone).date()
user, made = get_user_model().objects.get_or_create(username="preview@example.test", defaults={"email":"preview@example.test"})
if made:
    user.set_password("Synthetic-preview-1345!")
    user.save()
    Profile.objects.create(user=user,full_name="Avery Patel",mobile="0000000000",consent_at=now)
    Preferences.objects.create(user=user)
    for i, (name, clock, stock) in enumerate([("Example prescription A", "08:00", 16),
                                               ("Example prescription B","13:00",3),
                                               ("Example prescription C","20:30",24)]):
        medicine = Medicine.objects.create(user=user,name=name,category="Tablet",dosage="See prescription",
                                           frequency="Daily",start=today-timedelta(days=10),food="after")
        Schedule.objects.create(medicine=medicine,time=clock,recurrence="daily",zone=zone.key)
        Inventory.objects.create(medicine=medicine,initial=30,remaining=stock,threshold=4)
        for days in range(7):
            at = (now-timedelta(days=days,minutes=45+i*6)).replace(second=0,microsecond=0)
            status = ["taken","taken","skipped","missed"][(days+i) % 4]
            event = Reminder.objects.create(medicine=medicine,scheduled=at,due=at,status=status,dosage=medicine.dosage)
            MedicationLog.objects.create(reminder=event,status=status,user_reported=status!="missed")
        materialize(medicine.pk,now)
    doctor = Doctor.objects.create(user=user,name="Dr. R. Sen",specialization="General practice",clinic="Example Health Clinic")
    visit = Appointment.objects.create(user=user,doctor=doctor,at=now+timedelta(days=3),kind="followup")
    update_alerts(visit,[1440,60],now)
    Appointment.objects.create(user=user,doctor=doctor,at=now-timedelta(days=3),kind="routine",status="completed")
    notify(user.pk,"preview:refill","refill","Medicine refill","Example prescription B has 3 units remaining.","/inventory/")
    notify(user.pk,"preview:system","system","Welcome to Medicine Timing","Review alert preferences in your profile.","/profile/")
