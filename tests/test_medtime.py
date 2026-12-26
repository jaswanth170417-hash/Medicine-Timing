import re
from datetime import timedelta
from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from accounts.models import User, VerifiedContact
from reminders.models import Reminder


@override_settings(ALLOWED_HOSTS=["testserver"],EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class MedTime(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client(enforce_csrf_checks=True)
        self.url = "/api/v1/"
        self.data = dict(full_name="Test Member",email="member@example.org",mobile="+919876543210",
                         password="Secure-cedar-457!fire", consent=True)
        self.token = self.client.get(self.url+"auth/login/").json()["csrf"]
        self.assertEqual(self.client.post(self.url+"auth/register/",self.data).status_code,403)
        response = self.send("auth/register/",self.data)
        self.assertEqual(response.status_code,201,response.content)
        self.token = response.json()["csrf"]

    def send(self,path,data,method="post"):
        return getattr(self.client,method)(self.url+path,data,content_type="application/json",HTTP_X_CSRFTOKEN=self.token)

    def test_language_only_update_supports_legacy_contact_data(self):
        user = User.objects.get(email=self.data["email"])
        user.profile.mobile = "legacy"
        user.profile.save(update_fields=["mobile"])
        response = self.send("profile/", {"language": "te"}, "patch")
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.client.get(self.url + "profile/").json()["language"], "te")
        user.profile.refresh_from_db()
        self.assertEqual(user.profile.mobile, "legacy")
        self.assertEqual(self.send("profile/", {"language": "invalid"}, "patch").status_code, 400)

    def test_receipt_is_single_use_and_stock_is_optional(self):
        response = self.send("medications/", dict(name="Test", category="Tablet", dosage="As prescribed",
            frequency="Daily", food="none", start=str(timezone.localdate()), times=["09:00"],
            recurrence="daily", quantity=12, threshold=2))
        pk = response.json()["id"]
        event = Reminder.objects.create(medicine_id=pk, scheduled=timezone.now(), due=timezone.now())
        base = f"reminders/{event.pk}/"
        first = self.send(base+"taken/?receipt=1", {}).json()
        self.assertEqual(first["deducted"], 0)
        self.assertEqual(self.send(base+"undo/", {"receipt": first["receipt"]}).status_code, 204)
        self.send(f"medications/{pk}/", {"units_per_dose": 3}, "patch")
        second = self.send(base+"taken/?receipt=1", {}).json()
        self.assertEqual(second["deducted"], 3)
        self.assertEqual(self.send(base+"undo/", {"receipt": first["receipt"]}).status_code, 409)
        self.assertEqual(self.send(base+"undo/", {"receipt": second["receipt"]}).status_code, 204)
        self.assertEqual(self.send(base+"undo/", {"receipt": second["receipt"]}).status_code, 409)
        self.assertEqual(event.medicine.inventory.remaining, 12)

    def test_events(self):
        response = self.send("medications/",dict(name="Record",category="Tablet",dosage="As prescribed",
            frequency="Daily",food="none",start=str(timezone.localdate()-timedelta(days=1)),times=["09:00"],
            recurrence="daily",quantity=12,threshold=2,units_per_dose=1))
        self.assertEqual(response.status_code,201,response.content)
        pk = response.json()["id"]
        path = "medications/"+pk+"/"
        self.assertEqual(self.send(path,{"name":"Changed"},"patch").status_code,200)
        data = dict(medicine=pk,scheduled=(timezone.now()+timedelta(hours=1)).isoformat())
        event = self.send("reminders/",data).json()["id"]
        self.assertEqual(self.send("reminders/",data).status_code,409)
        Reminder.objects.filter(pk=event).update(scheduled=timezone.now(),due=timezone.now())
        action = "reminders/"+event+"/taken/"
        self.assertEqual(self.send(action,{}).status_code,204)
        self.assertEqual(self.send(action,{}).status_code,409)
        self.assertEqual(self.client.get(self.url+"inventory/").json()["results"][0]["remaining"],11)
        refill = "inventory/"+pk+"/add/"
        change = {"expected":11, "units":4}
        self.assertEqual(self.send(refill,change).json()["remaining"],15)
        self.assertEqual(self.send(refill,change).status_code,409)
        self.assertEqual(self.client.get(self.url+refill).json()["results"][0]["balance"],15)
        for route in ("calendar","dashboard","reports/weekly","reports/monthly","reports/daily","medications","reminders"):
            self.assertEqual(self.client.get(self.url+route+"/").status_code,200)
        self.assertEqual(self.client.get(self.url+"dashboard/").json()["counts"]["taken"],1)
        self.client.force_login(User.objects.create_user("another",email="another@example.org"))
        self.assertEqual(self.client.get(self.url+path).status_code,404)
        self.assertEqual(self.send(refill,change).status_code,404)
        self.assertEqual(self.client.get(self.url+refill).status_code,404)
        self.assertEqual(self.client.get(self.url+"calendar/").json()["count"],0)

    def test_settings(self):
        self.client.post("/identity/email/",HTTP_X_CSRFTOKEN=self.token)
        code = re.search(r"[0-9]{6}",mail.outbox[0].body).group()
        self.client.post("/identity/email/",{"code":code},HTTP_X_CSRFTOKEN=self.token)
        self.assertTrue(VerifiedContact.objects.filter(email=self.data["email"]).exists())
        change = {"email":"new@example.org"}
        self.assertEqual(self.send("profile/",change,"patch").status_code,400)
        change["current_password"] = self.data["password"]
        self.assertEqual(self.send("profile/",change,"patch").status_code,200)
        self.assertFalse(VerifiedContact.objects.filter(email=self.data["email"]).exists())
        for route in ("about","features","how-it-works","faq","contact","reminders","medicines"):
            self.assertEqual(self.client.get("/"+route+"/").status_code,200)
        self.assertEqual(self.send("auth/refresh/",{}).status_code,200)
        self.assertEqual(self.send("auth/logout/",{}).status_code,204)
        self.assertEqual(self.client.get(self.url+"dashboard/").status_code,403)
        self.assertEqual(self.send("auth/login/",dict(email="new@example.org",password=self.data["password"])).status_code,200)

    def test_interval_and_standalone(self):
        today = timezone.localdate()
        data = dict(name="Record",category="Tablet",dosage="Recorded",food="none",frequency="Custom",
                    start=str(today),times=["09:00"],recurrence="custom",interval_days=3)
        response = self.send("medications/",data)
        self.assertEqual(response.status_code,201,response.content)
        pk = response.json()["id"]
        events = list(Reminder.objects.filter(medicine_id=pk))
        self.assertGreater(len(events),2)
        self.assertEqual(events[1].scheduled-events[0].scheduled,timedelta(days=3))
        single = self.send("reminders/",dict(medicine=pk,scheduled=(timezone.now()+timedelta(hours=4)).isoformat()))
        self.assertEqual(single.status_code,201)
        self.assertEqual(self.send("medications/"+pk+"/",{"times":["10:45"]},"patch").status_code,200)
        self.assertEqual(Reminder.objects.get(pk=single.json()["id"]).status,"upcoming")
        self.assertEqual(self.send("medications/",dict(data,interval_days=0)).status_code,400)
