"""Session-authenticated MedTime API. All object queries start from the signed-in user."""
import logging
import os
import re
import unicodedata

import requests
from datetime import timedelta

from django.contrib.auth import authenticate, login, logout
from django.db import transaction, IntegrityError
from django.db.models import Count, F, Q
from core.periods import midnight, scheduled_between
from django.forms.models import model_to_dict
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.urls import path
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from rest_framework import serializers
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from accounts.forms import Registration, ProfileForm
from accounts.models import User, Preferences, Profile
from accounts.views import create_account, save_profile
from core.storage import remove
from core.security import client_ip, login_limited, login_succeeded, over_limit
from inventory.models import Inventory, Refill
from accounts.identity import options
from medicines.models import Medicine
from medicines.views import MedicineForm, MedicinePhotoError, save_medicine
from notifications.models import ChannelPreference
from reminders.models import Reminder
from reminders.services import dismiss_medicine_refill_alerts, respond, ACTIVE
from reminders.views import ResponseForm


def checked(form):
    if not form.is_valid():
        raise ValidationError(form.errors)
    return form


def body(request, allowed):
    if not isinstance(request.data, dict):
        raise ValidationError("Expected an object.")
    data = request.data.dict() if hasattr(request.data, "dict") else request.data.copy()
    data.pop("csrfmiddlewaretoken", None)
    if "upload" in data and "upload" not in request.FILES:
        raise ValidationError("Use multipart form data for file uploads.")
    if set(data) - set(allowed):
        raise ValidationError("Unsupported fields.")
    for key, value in data.items():
        if isinstance(value, dict) or (isinstance(value, list) and key not in {"weekdays", "times"}):
            raise ValidationError("Invalid field type.")
        if isinstance(value, list) and any(isinstance(v, (dict, list)) for v in value):
            raise ValidationError("Expected a flat array.")
    return data


def page(request, rows):
    pager = PageNumberPagination()
    pager.page_size = 30
    return pager.get_paginated_response(pager.paginate_queryset(rows, request))


class LoginLimit(UserRateThrottle):
    rate = "8/min"
    scope = "identity"

    def get_ident(self, request):
        return client_ip(request)

    def allow_request(self, request, view):
        if request.method != "POST" or view.kwargs.get("action") == "logout":
            return True
        return super().allow_request(request, view)


@method_decorator(csrf_protect, name="dispatch")
class Identity(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [LoginLimit]

    def get(self, request, action):
        if not request.user.is_authenticated and over_limit(
            "identity-bootstrap", client_ip(request), 60, seconds=60
        ):
            return Response({"detail": "Try again later."}, status=429, headers={"Retry-After": "60"})
        return Response({"csrf":get_token(request), **options(request)})

    def post(self, request, action):
        allowed = {"login": {"email", "password"}, "register": set(Registration.base_fields) | {"password"}}
        data = body(request, allowed.get(action, set()))
        if action == "logout":
            logout(request)
            return Response(status=204)
        if action == "refresh":
            if not request.user.is_authenticated:
                raise PermissionDenied()
            request.session.cycle_key()
            user = request.user
        else:
            if request.user.is_authenticated:
                raise ValidationError("Sign out first.")
            if action == "register":
                if "password" in data:
                    data["password1"] = data["password2"] = data.pop("password")
                try:
                    with transaction.atomic():
                        user = create_account(checked(Registration(data)))
                except IntegrityError:
                    raise ValidationError("Account already exists.")
            else:
                identifier = unicodedata.normalize("NFKC", str(data.get("email",""))).strip().lower()
                if login_limited(request, identifier):
                    return Response({"detail":"Try again later."},status=429,headers={"Retry-After":"300"})
                user = authenticate(request, username=identifier,
                                    password=str(data.get("password","")))
                if not user or user.is_staff:
                    raise PermissionDenied("Invalid member credentials.")
                login_succeeded(identifier)
            login(request, user, backend="accounts.backends.CareBackend")
            request.session.set_expiry(0)
        return Response({"id":user.pk,"csrf":get_token(request)},status=201 if action=="register" else 200)


class MedicationData(serializers.ModelSerializer):
    has_photo = serializers.SerializerMethodField()

    def get_has_photo(self, item):
        return bool(item.photo)

    schedules = serializers.SerializerMethodField()
    initial = serializers.IntegerField(source="inventory.initial", read_only=True)
    remaining = serializers.IntegerField(source="inventory.remaining", read_only=True)
    threshold = serializers.IntegerField(source="inventory.threshold", read_only=True)

    def get_schedules(self, item):
        return [{"time":s.time,"recurrence":s.recurrence,"weekdays":s.weekdays,"zone":s.zone,"interval_days":s.interval_days}
                for s in item.schedules.all()]

    class Meta:
        model = Medicine
        fields = ("id","has_photo","name","category","dosage","frequency","food","start","end","doctor",
                  "instructions","units_per_dose","paused","archived","schedules","initial","remaining","threshold")


class Medications(APIView):
    def get(self, request, pk=None):
        items = Medicine.objects.filter(user=request.user).select_related("inventory").prefetch_related("schedules")
        if pk:
            return Response(MedicationData(get_object_or_404(items,pk=pk)).data)
        q = request.GET.get("q", "")[:150]
        rows = items.filter(name__icontains=q).order_by("name", "id")
        pager = PageNumberPagination()
        pager.page_size = 30
        response = pager.get_paginated_response(MedicationData(pager.paginate_queryset(rows,request),many=True).data)
        return response

    @transaction.atomic
    def delete(self, request, pk):
        item = get_object_or_404(Medicine.objects.select_for_update(),user=request.user,pk=pk)
        dismiss_medicine_refill_alerts(item)
        item.delete()
        transaction.on_commit(lambda: remove("medicine-photographs",item.photo), robust=True)
        return Response(status=204)

    def post(self, request):
        return self.write(request)

    def patch(self, request, pk):
        return self.write(request,pk)

    @transaction.atomic
    def write(self, request, pk=None):
        item = get_object_or_404(Medicine.objects.select_related("inventory").select_for_update(of=("self",)),user=request.user,pk=pk) if pk else Medicine(user=request.user)
        data = model_to_dict(item)
        data.setdefault("threshold",0)
        data.setdefault("recurrence","daily")
        schedules = list(item.schedules.order_by("time")) if pk else []
        if schedules:
            data.update(times=", ".join(s.time.strftime("%H:%M") for s in schedules),
                        recurrence=schedules[0].recurrence, weekdays=schedules[0].weekdays,
                        interval_days=schedules[0].interval_days,threshold=item.inventory.threshold)
        changes = body(request, set(MedicineForm.base_fields) | {"paused", "archived"})
        if pk and "quantity" in changes:
            raise ValidationError("Use inventory corrections to change stock.")
        data.update(changes)
        if not isinstance(data.get("weekdays",[]),list) and not hasattr(request.data,"getlist"):
            raise ValidationError("Weekdays must be an array.")
        if hasattr(request.data,"getlist"):
            data["weekdays"] = request.data.getlist("weekdays") or data.get("weekdays",[])
        if isinstance(data.get("times"),list):
            data["times"] = ",".join(map(str,data["times"]))
        for key in ("paused","archived"):
            if key in changes:
                setattr(item,key,serializers.BooleanField().run_validation(changes[key]))
        form = checked(MedicineForm(data, request.FILES, instance=item))
        try:
            save_medicine(request.user, form)
        except MedicinePhotoError as exc:
            raise ValidationError({"upload": str(exc)}) from exc
        if item.paused or item.archived:
            item.reminders.filter(status__in=ACTIVE).update(status="cancelled")
        item = Medicine.objects.select_related("inventory").prefetch_related("schedules").get(pk=item.pk)
        return Response(MedicationData(item).data,status=200 if pk else 201)


class EventInput(serializers.Serializer):
    medicine = serializers.UUIDField()
    scheduled = serializers.DateTimeField()

    def validate_scheduled(self, value):
        if value <= timezone.now():
            raise ValidationError("Choose a future time.")
        return value


class Events(APIView):
    def get(self, request):
        rows = Reminder.objects.filter(medicine__user=request.user).order_by("scheduled","id")
        bounds = [serializers.DateField().run_validation(request.GET[key]) if key in request.GET else None
                  for key in ("start", "end")]
        rows = scheduled_between(rows, *bounds)
        if "status" in request.GET:
            rows = rows.filter(status=serializers.ChoiceField(Reminder.Status.choices).run_validation(request.GET["status"]))
        return page(request, rows.values("id","medicine_id","medicine__name","scheduled","due","status","dosage",
                                         "log__created_at","log__user_reported"))

    @transaction.atomic
    def post(self, request, pk=None, action=None):
        if pk:
            if action == "undo":
                from reminders.services import undo_taken
                receipt = serializers.UUIDField().run_validation(body(request, {"receipt"}).get("receipt"))
                if not undo_taken(request.user, pk, receipt):
                    return Response({"detail": "Undo expired or stock changed."}, status=409)
                return Response(status=204)
            data = checked(ResponseForm({**body(request, {"minutes", "units"}),"action":action})).cleaned_data
            if not respond(request.user,pk,action,data["units"],data["minutes"] or 10):
                return Response({"detail":"Reminder unavailable."},status=409)
            if action == "taken" and request.GET.get("receipt") == "1":
                log = Reminder.objects.get(pk=pk).log
                return Response({"receipt": log.pk, "deducted": log.deducted})
            return Response(status=204)
        form = EventInput(data=body(request, {"medicine", "scheduled"}))
        form.is_valid(raise_exception=True)
        at = form.validated_data["scheduled"]
        med = get_object_or_404(Medicine.objects.select_for_update(),user=request.user,
                                pk=form.validated_data["medicine"],paused=False,archived=False)
        day = timezone.localdate(at)
        if day < med.start or (med.end and day > med.end):
            raise ValidationError("Outside the medication date range.")
        event,created = Reminder.objects.get_or_create(medicine=med,scheduled=at,defaults={"standalone":True,"due":at,"dosage":med.dosage})
        return Response({"id":event.pk,"status":event.status},status=201 if created else 409)


class Stock(APIView):
    def get(self,request):
        return page(request, Inventory.objects.filter(medicine__user=request.user).order_by("id").values(
            "medicine_id","medicine__name","initial","remaining","threshold"))


class AddStock(APIView):
    def get(self, request, pk):
        stock = get_object_or_404(Inventory, medicine_id=pk, medicine__user=request.user)
        return page(request, stock.history.exclude(reason="taken").order_by("-created_at", "id").values(
            "created_at", "reason", "change", "balance"))

    @transaction.atomic
    def post(self, request, pk):
        values = body(request, {"units", "expected"})
        units = serializers.IntegerField(min_value=1, max_value=1000000).run_validation(values.get("units"))
        expected = serializers.IntegerField(min_value=0).run_validation(values.get("expected"))
        stock = get_object_or_404(Inventory.objects.select_for_update(), medicine__user=request.user, medicine_id=pk)
        if stock.remaining != expected:
            return Response({"detail": "Stock changed. Refresh before adding units."}, status=409)
        if expected + units > 1000000:
            raise ValidationError("Quantity exceeds the stock limit.")
        stock.remaining += units
        stock.save(update_fields=["remaining", "updated_at"])
        Refill.objects.create(inventory=stock, change=units, balance=stock.remaining, reason="refill")
        return Response({"remaining": stock.remaining})


def combined_summary(rows, starts, end, low_stock):
    # Share one live snapshot across periods. No private records survive the request.
    grouped = scheduled_between(rows, min(starts.values()), end).order_by().values("status")
    counts = list(grouped.annotate(**{
        key: Count("pk", filter=Q(scheduled__gte=midnight(day)))
        for key, day in starts.items()
    }))
    return {
        key: {"start": day, "end": end, "low_stock": low_stock,
              "counts": {**dict.fromkeys(Reminder.Status.values, 0),
                         **{row["status"]: row[key] for row in counts}}}
        for key, day in starts.items()
    }


class Summary(APIView):
    def get(self, request, period="daily"):
        end = timezone.localdate()
        starts = {"daily": end, "weekly": end - timedelta(days=6), "monthly": end.replace(day=1)}
        rows = Reminder.objects.filter(medicine__user=request.user)
        if "medicine" in request.GET:
            rows = rows.filter(medicine_id=serializers.UUIDField().run_validation(request.GET["medicine"]))
        low = Inventory.objects.filter(medicine__user=request.user, medicine__archived=False,
                                       remaining__lte=F("threshold")).count()
        if request.GET.get("periods") == "all":
            return Response(combined_summary(rows, starts, end, low))
        start = starts[period]
        counts = dict(scheduled_between(rows, start, end).order_by().values_list("status").annotate(n=Count("pk")))
        return Response({"start": start, "end": end, "low_stock": low,
                         "counts": {status: counts.get(status, 0) for status in Reminder.Status.values}})


class Settings(APIView):
    def get(self,request):
        user = request.user
        profile = getattr(user, "profile", None) or get_object_or_404(Profile, user=user)
        prefs = getattr(user, "preferences", None) or Preferences.objects.get_or_create(user=user)[0]
        channels = getattr(user, "channels", None) or ChannelPreference.objects.get_or_create(user=user)[0]
        return Response(dict(model_to_dict(profile,fields=["full_name","mobile","timezone","language"]),
                             has_photo=bool(profile.photo),email=user.email,theme=prefs.theme,private_alerts=prefs.private_alerts,
                             email_alerts=channels.email,sms_alerts=channels.sms,whatsapp_alerts=channels.whatsapp))

    @transaction.atomic
    def patch(self,request):
        # Reload after obtaining the same lock as the web profile form.
        user = get_object_or_404(
            User.objects.select_related("profile", "preferences", "channels").select_for_update(of=("self",)),
            pk=request.user.pk, is_active=True,
        )
        request.user = user
        data = self.get(request).data
        writable = set(ProfileForm.base_fields)
        if user.role == User.Role.CHILD:
            writable -= {"email", "mobile", "email_alerts", "sms_alerts", "whatsapp_alerts"}
        changes = body(request, writable)
        if set(changes) == {"language"}:
            # A language-only update must also work for profiles with legacy contact data.
            field = Profile._meta.get_field("language")
            language = serializers.ChoiceField(choices=field.choices).run_validation(changes["language"])
            profile = get_object_or_404(Profile, user=user)
            profile.language = language
            profile.save(update_fields=["language", "updated_at"])
            return self.get(request)
        data.update(changes)
        form = ProfileForm(data,request.FILES,instance=user.profile)
        if user.role == User.Role.CHILD:
            for key in ("email","mobile","email_alerts","sms_alerts","whatsapp_alerts"):
                del form.fields[key]
        try:
            channels = getattr(user, "channels", None) or ChannelPreference.objects.get(user=user)
            save_profile(user,checked(form),user.preferences,channels)
        except IntegrityError:
            raise ValidationError("The contact details could not be saved.")
        return self.get(request)


class HelperLimit(UserRateThrottle):
    scope = "openrouter_helper"
    rate = "6/minute"


helper_logger = logging.getLogger(__name__)
SYMPTOM_QUESTION = re.compile(
    r"\b(?:fever|chills|cough|headache|vomiting|dizziness|rash|chest pain|shortness of breath)\b"
    r"|జ్వరం|దగ్గు|తలనొప్పి",
    re.IGNORECASE,
)


class Helper(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [HelperLimit]

    def post(self, request):
        data = body(request, {"question", "language"})
        question = serializers.CharField(max_length=500).run_validation(data.get("question"))
        language = serializers.ChoiceField(choices=["en", "te"]).run_validation(data.get("language", "en"))
        if SYMPTOM_QUESTION.search(question):
            answer = (
                "ఈ సహాయకుడు యాప్ వాడకంపై మాత్రమే సహాయం చేస్తాడు. "
                "లక్షణాల గురించి వైద్యుడిని లేదా ఆరోగ్య నిపుణుడిని సంప్రదించండి."
                if language == "te" else
                "I can help you use Medicine-Timing. For symptoms such as fever, "
                "contact a healthcare professional for advice."
            )
            return Response({"answer": answer})
        key = os.getenv("OPENROUTER_API_KEY")
        if not key:
            helper_logger.warning("OpenRouter key is missing")
            return Response({"detail": "Online helper is unavailable."}, status=503)
        try:
            response = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {key}"},
                json={
                    "models": ["z-ai/glm-5.3:free", "openrouter/free"],
                    "reasoning": {"enabled": False},
                    "max_tokens": 300,
                    "provider": {"data_collection": "deny", "zdr": True},
                    "messages": [
                        {"role": "system", "content": (
                            "You are Medicine-Timing app support. Answer only questions about "
                            "using medicine schedules, reminders, refills, appointments, and "
                            "account features in this app. You cannot see saved records. "
                            "Never offer medical advice, dosing information, or treatment guidance. "
                            "Refer medical questions to a doctor or pharmacist. "
                            f"Use {'Telugu' if language == 'te' else 'English'}. Keep answers short."
                        )},
                        {"role": "user", "content": question},
                    ],
                },
                timeout=(4, 12),
                allow_redirects=False,
            )
            if response.status_code != 200:
                helper_logger.warning("OpenRouter returned HTTP %s", response.status_code)
                return Response({"detail": "Online helper is unavailable."}, status=503)
            answer = response.json()["choices"][0]["message"]["content"]
            if isinstance(answer, str) and answer.strip():
                return Response({"answer": answer.strip()})
        except (requests.RequestException, ValueError, KeyError, IndexError, TypeError) as exc:
            helper_logger.warning("OpenRouter request failed: %s", type(exc).__name__)
        return Response({"detail": "Online helper is unavailable."}, status=503)


urlpatterns = [
    path("helper/", Helper.as_view()),
    *[path(f"auth/{action}/",Identity.as_view(),{"action":action}) for action in ("login","register","logout","refresh")],
    path("medications/",Medications.as_view(http_method_names=["get","post","options","head"])),
    path("medications/<uuid:pk>/",Medications.as_view(http_method_names=["get","patch","delete","options","head"])),
    path("reminders/",Events.as_view()),
    *[path(f"reminders/<uuid:pk>/{action}/",Events.as_view(http_method_names=["post","options"]),{"action":action})
      for action in ("taken","skipped","snooze","undo")],
    path("calendar/",Events.as_view(http_method_names=["get","options","head"])),
    path("dashboard/",Summary.as_view()),
    path("inventory/<uuid:pk>/add/",AddStock.as_view()),
    path("inventory/",Stock.as_view()),
    path("profile/",Settings.as_view()),
    *[path(f"reports/{period}/",Summary.as_view(),{"period":period}) for period in ("daily","weekly","monthly")],
]
