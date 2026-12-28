from datetime import timedelta

from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core import mail
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import Preferences, Profile
from appointments.models import Appointment
from appointments.services import deliver
from medicines.models import Medicine
from notifications.models import Notification
from reminders.models import MedicationLog, Reminder
from reminders.services import materialize, reconcile_reminder
from reports.models import GeneratedReport

@override_settings(ALLOWED_HOSTS=["testserver"], EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class Workflows(TestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user("owner@example.com","owner@example.com","long-birch-trail-732")
        Profile.objects.create(user=self.user,full_name="Test Owner",mobile="1234567890",consent_at=timezone.now())
        Preferences.objects.create(user=self.user)
        self.client.force_login(self.user)
        self.now = timezone.now()
        self.day = self.now.astimezone(ZoneInfo("Asia/Kolkata")).date()
        self.medicine_payload = {"name":"Example prescription","category":"Tablet","dosage":"As prescribed",
             "frequency":"Daily","food":"after","start":self.day,"times":"08:00,20:00",
             "recurrence":"daily","quantity":12,"threshold":3}
        self.visit_payload = {"doctor-name":"Dr Example","doctor-clinic":"Test Clinic","visit-kind":"followup",
                              "visit-at":self.local_input(2),"visit-intervals":["1440","60"],"visit-custom":"10"}

    def local_input(self, days):
        return (self.now+timedelta(days=days)).astimezone(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%dT%H:%M")

    def add_medicine(self):
        response = self.client.post(reverse("medicine-add"),self.medicine_payload)
        self.assertEqual(response.status_code,302, response.context["form"].errors if response.context else "")
        return Medicine.objects.get(user=self.user)

    def test_blank_stock_does_not_trigger_refill(self):
        self.medicine_payload["quantity"] = ""
        medicine = self.add_medicine()
        self.assertFalse(hasattr(medicine, "inventory"))
        self.assertFalse(Notification.objects.filter(user=self.user, kind="refill").exists())
        self.assertContains(self.client.get(reverse("medicines")), "Stock not tracked")

    def test_zero_stock_alert_is_dismissed_when_medicine_is_deleted(self):
        self.medicine_payload["quantity"] = 0
        medicine = self.add_medicine()
        alert = Notification.objects.get(user=self.user, kind="refill")
        self.assertEqual(medicine.inventory.remaining, 0)
        self.assertFalse(alert.dismissed)
        response = self.client.post(reverse("medicine-change", args=[medicine.pk]), {"action": "delete"})
        self.assertEqual(response.status_code, 302)
        alert.refresh_from_db()
        self.assertTrue(alert.dismissed)

    @override_settings(DEBUG=False, PRIVATE_MEDIA_ROOT="", SUPABASE_URL="")
    def test_medicine_photo_failure_can_retry_without_duplicate(self):
        from pathlib import Path
        from django.conf import settings
        from django.core.files.uploadedfile import SimpleUploadedFile

        photo = (Path(settings.BASE_DIR) / "static/images/logo.png").read_bytes()
        for url in (reverse("medicine-add"), "/api/v1/medications/"):
            image = SimpleUploadedFile("sample.png", photo, content_type="image/png")
            response = self.client.post(url, {**self.medicine_payload, "upload": image})
            self.assertContains(response, "Photo upload failed", status_code=400 if url.startswith("/api") else 200)
        self.assertFalse(Medicine.objects.exists())
        result = self.client.post("/api/v1/medications/", self.medicine_payload, content_type="application/json")
        self.assertEqual(result.status_code, 201)
        self.assertEqual(Medicine.objects.get().schedules.count(), 2)

    def add_visit(self):
        response = self.client.post(reverse("appointment-add"),self.visit_payload)
        self.assertEqual(response.status_code,302)
        return Appointment.objects.get(user=self.user)

    def test_public_and_private_pages_render(self):
        for name in ("home","privacy","terms","dashboard","medicines","medicine-add","reminders","appointments",
                     "appointment-add","calendar","inventory","reports","notifications","profile","password_change"):
            with self.subTest(page=name):
                self.assertEqual(self.client.get(reverse(name)).status_code,200)

    def test_registration_login_logout_and_password_reset(self):
        self.client.logout()
        password = "harbor-butterfly-drift-739!"
        response = self.client.post(reverse("register"),{"full_name":"New User","mobile":"9876543210",
             "email":"New@Example.com","password1":password,"password2":password,"consent":"on"})
        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(get_user_model().objects.get(email="new@example.com").profile.full_name,"New User")
        self.assertEqual(self.client.get(reverse("logout")).status_code,405)
        self.client.post(reverse("logout"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code,302)
        self.assertEqual(self.client.post(reverse("login"),{"email":"new@example.com","password":password,"remember":"on"}).status_code,302)
        self.assertFalse(self.client.session.get_expire_at_browser_close())
        self.client.post(reverse("password_reset"),{"email":"new@example.com"})
        self.assertIn("/password/reset/",mail.outbox[0].body)

    def test_login_rate_limit_and_csrf(self):
        anonymous = Client(enforce_csrf_checks=True)
        self.assertEqual(anonymous.post(reverse("login"),{"email":"bad@example.com"}).status_code,403)
        for _ in range(8):
            response = self.client_class().post(reverse("login"),{"email":"bad@example.com","password":"invalid"})
            self.assertEqual(response.status_code,200)
        self.assertEqual(self.client_class().post(reverse("login"),{"email":"bad@example.com"}).status_code,429)

    def test_medicine_validation_crud_pause_and_resume(self):
        response = self.client.post(reverse("medicine-add"),dict(self.medicine_payload,times="99:99"))
        self.assertContains(response,"valid times")
        item = self.add_medicine()
        self.assertEqual(item.schedules.count(),2)
        total = item.reminders.count()
        materialize(item.pk,timezone.now())
        self.assertEqual(item.reminders.count(),total)
        self.assertContains(self.client.get(reverse("medicine-detail",args=[item.pk])), item.name)
        response = self.client.post(reverse("medicine-edit",args=[item.pk]),dict(self.medicine_payload,name="Updated"))
        self.assertEqual(response.status_code,302)
        item.refresh_from_db()
        self.assertEqual(item.name,"Updated")
        endpoint = reverse("medicine-change",args=[item.pk])
        self.client.post(endpoint,{"action":"pause"})
        self.assertFalse(item.reminders.exclude(status="cancelled").exists())
        self.client.post(endpoint,{"action":"resume"})
        self.assertTrue(item.reminders.filter(status="upcoming").exists())
        self.client.post(endpoint,{"action":"archive"})
        item.refresh_from_db()
        self.assertTrue(item.archived)
        self.client.post(endpoint,{"action":"delete"})
        self.assertFalse(Medicine.objects.filter(pk=item.pk).exists())

    def test_reminder_snooze_taken_and_missed(self):
        item = self.add_medicine()
        due = self.now-timedelta(minutes=2)
        event = Reminder.objects.create(medicine=item,scheduled=due,due=due,dosage=item.dosage)
        reconcile_reminder(event.pk,self.now)
        reconcile_reminder(event.pk,self.now)
        self.assertEqual(Notification.objects.filter(kind="medicine").count(),1)
        path = reverse("reminder-detail",args=[event.pk])
        self.client.post(path,{"action":"snooze","minutes":"10"})
        event.refresh_from_db()
        self.assertGreater(event.due,self.now)
        self.client.post(path,{"action":"taken","units":"2"})
        self.client.post(path,{"action":"taken","units":"2"})
        item.inventory.refresh_from_db()
        self.assertEqual(item.inventory.remaining,10)
        self.assertEqual(MedicationLog.objects.filter(reminder=event).count(),1)
        missed = Reminder.objects.create(medicine=item,scheduled=due-timedelta(hours=3),due=due-timedelta(hours=3),dosage=item.dosage)
        reconcile_reminder(missed.pk,self.now)
        missed.refresh_from_db()
        self.assertEqual(missed.status,"missed")
        self.assertFalse(missed.log.user_reported)

    def test_one_time_and_selected_weekdays(self):
        item = self.add_medicine()
        calls = item.reminders.count()
        self.assertGreater(calls,1)
        response = self.client.post(reverse("medicine-edit",args=[item.pk]),
                                    dict(self.medicine_payload,recurrence="once",start=self.day + timedelta(days=1)))
        self.assertEqual(response.status_code,302)
        self.assertEqual(item.reminders.filter(status="upcoming").count(),2)
        chosen = (self.day + timedelta(days=3)).weekday()
        self.client.post(reverse("medicine-edit",args=[item.pk]),
                         dict(self.medicine_payload,recurrence="weekly",weekdays=[chosen]))
        self.assertTrue(all(e.scheduled.astimezone(ZoneInfo("Asia/Kolkata")).weekday()==chosen
                            for e in item.reminders.filter(status="upcoming")))

    def test_appointment_reschedule_cancel_and_duplicate_alerts(self):
        visit = self.add_visit()
        old = list(visit.alerts.values_list("pk",flat=True))
        first = visit.alerts.earliest("due")
        deliver(first.pk,first.due)
        deliver(first.pk,first.due)
        self.assertEqual(Notification.objects.filter(kind="followup").count(),1)
        response = self.client.post(reverse("appointment-edit",args=[visit.pk]),
                                    dict(self.visit_payload,**{"visit-at":self.local_input(5)}))
        self.assertEqual(response.status_code,302)
        visit.refresh_from_db()
        self.assertEqual(visit.status,"rescheduled")
        self.assertTrue(visit.alerts.filter(pk__in=old,cancelled=True).exists())
        self.assertEqual(visit.alerts.filter(cancelled=False,delivered_at__isnull=True).count(),3)
        self.client.post(reverse("appointment-change",args=[visit.pk]),{"status":"cancelled"})
        self.assertFalse(visit.alerts.filter(cancelled=False,delivered_at__isnull=True).exists())

    def test_private_records_are_owner_scoped(self):
        item = self.add_medicine()
        visit = self.add_visit()
        other = get_user_model().objects.create_user("other@example.com","other@example.com","very-long-password")
        self.client.force_login(other)
        for name,pk in (("medicine-detail",item.pk),("medicine-edit",item.pk),("appointment-detail",visit.pk),
                        ("appointment-edit",visit.pk),("inventory-edit",item.inventory.pk)):
            self.assertEqual(self.client.get(reverse(name,args=[pk])).status_code,404)
        for name in ("dashboard","calendar","reports","medicines","appointments"):
            page = self.client.get(reverse(name))
            self.assertNotContains(page,item.name)
            self.assertNotContains(page,visit.doctor.name)

    def test_calendar_and_report_exports(self):
        item = self.add_medicine()
        visit = self.add_visit()
        for mode in ("day","week","month"):
            query = {"view":mode,"date":timezone.localtime(visit.at,ZoneInfo("Asia/Kolkata")).date().isoformat()}
            self.assertContains(self.client.get(reverse("calendar"),query),visit.doctor.name)
        response = self.client.get(reverse("reports"),{"download":"csv","module":"inventory"})
        self.assertContains(response,item.name)
        with override_settings(DEBUG=True,SUPABASE_URL="",STORAGES={"default":{"BACKEND":"django.core.files.storage.InMemoryStorage"}}):
            response = self.client.post(reverse("reports"),{"download":"pdf"})
            self.assertEqual(response.status_code,200)
            self.assertTrue(response.content.startswith(b"%PDF"))
            saved = GeneratedReport.objects.get(user=self.user)
            self.assertEqual(self.client.get(reverse("report-download",args=[saved.pk])).status_code,200)

    def test_invalid_subscription_and_service_worker(self):
        response = self.client.post(reverse("push-subscribe"), {"endpoint":"https://example.org/push"}, content_type="application/json")
        self.assertEqual(response.status_code,400)
        worker = self.client.get(reverse("service-worker"))
        self.assertIn("text/javascript",worker["Content-Type"])
        self.assertIn(b"notificationclick",b"".join(worker.streaming_content))

    def test_profile_export_and_delete(self):
        self.assertContains(self.client.get(reverse("personal-export")),self.user.email)
        self.assertRedirects(self.client.post(reverse("account-delete"),{"password":"wrong"}),reverse("profile"))
        self.assertRedirects(self.client.post(reverse("account-delete"),{"password":"long-birch-trail-732"}),reverse("home"))
        self.assertFalse(get_user_model().objects.filter(pk=self.user.pk).exists())
