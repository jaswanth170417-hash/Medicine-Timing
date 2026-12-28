import hmac
import json
import re
from urllib.parse import urlsplit
from uuid import UUID

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import Resolver404, resolve
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods, require_POST

from appointments.models import Appointment
from medicines.models import Medicine
from notifications.messaging import (
    active_sms_provider,
    active_whatsapp_provider,
    apply_delivery_status,
    send_message,
    sms_enabled,
    verify_meta_signature,
    verify_twilio_signature,
    whatsapp_enabled,
)
from notifications.models import ChannelPreference, MessageLog, Notification, Subscription
from reminders.models import Reminder


def service_worker(request):
    response = FileResponse((settings.BASE_DIR / "static/js/service-worker.js").open("rb"), content_type="text/javascript")
    response["Cache-Control"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    return response


@login_required
def listing(request):
    items = Notification.objects.filter(user=request.user, dismissed=False).order_by("-created_at", "pk")
    channels = getattr(request.user, "channels", None) or ChannelPreference.objects.get_or_create(user=request.user)[0]
    message_logs = Paginator(MessageLog.objects.filter(user=request.user).order_by("-created_at", "pk"),20).get_page(request.GET.get("message_page"))
    medicines = Medicine.objects.filter(user=request.user, archived=False).select_related("inventory")[:40]
    appointments = (
        Appointment.objects.filter(
            user=request.user,
            status__in=[Appointment.Status.SCHEDULED, Appointment.Status.RESCHEDULED],
            at__gte=timezone.now(),
        )
        .select_related("doctor")
        .order_by("at")[:20]
    )
    return render(
        request,
        "notifications/list.html",
        {
            "items": Paginator(items,20).get_page(request.GET.get("page")),
            "vapid": settings.VAPID_PUBLIC_KEY,
            "channels": channels,
            "sms_enabled": sms_enabled(),
            "whatsapp_enabled": whatsapp_enabled(),
            "sms_provider": active_sms_provider(),
            "whatsapp_provider": active_whatsapp_provider(),
            "message_logs": message_logs,
            "medicines": medicines,
            "appointments": appointments,
        },
    )


def _dynamic_message_text(user, source: str, custom_note: str) -> tuple[str, str]:
    """Build a dynamic message strictly from records owned by `user`."""
    if source == "test":
        return "test", "Medicine-Timing test message: your reminders are connected."
    if source == "custom":
        text = " ".join(custom_note.strip().splitlines())
        if not text:
            raise ValueError("Enter a message to send.")
        return "manual", text[:300]
    if source.startswith("medicine:"):
        pk = UUID(source.split(":", 1)[1])
        med = get_object_or_404(Medicine.objects.select_related("inventory"), pk=pk, user=user)
        stock = getattr(med, "inventory", None)
        stock_text = f" ({stock.remaining} left)" if stock else ""
        return "medicine", f"Medicine-Timing reminder: {med.name} · {med.dosage} · {med.frequency}{stock_text}."
    if source.startswith("appointment:"):
        pk = UUID(source.split(":", 1)[1])
        appt = get_object_or_404(Appointment.objects.select_related("doctor"), pk=pk, user=user)
        when = timezone.localtime(appt.at).strftime("%b %d, %I:%M %p")
        label = appt.reason.strip()[:80] or appt.get_kind_display()
        return "appointment", f"Medicine-Timing appointment with {appt.doctor.name} on {when}: {label}."
    if source == "refills":
        low_meds = list(
            Medicine.objects.filter(user=user, archived=False, inventory__isnull=False)
            .select_related("inventory")
            .all()
        )
        low_items = [m for m in low_meds if m.inventory.remaining <= m.inventory.threshold]
        if not low_items:
            return "refill", "Medicine-Timing refill check: all active medicines are above their threshold."
        summary = ", ".join(f"{m.name} ({m.inventory.remaining} left)" for m in low_items[:5])
        return "refill", f"Medicine-Timing refill alert: {summary}."
    raise ValueError("Select a valid message type.")


@login_required
@require_POST
def send_message_view(request):
    channel = request.POST.get("channel", "").strip().lower()
    source = request.POST.get("source", "test").strip()
    custom_note = request.POST.get("message", "")
    if channel not in {MessageLog.Channel.SMS, MessageLog.Channel.WHATSAPP}:
        messages.error(request, "Choose SMS or WhatsApp.")
        return redirect("notifications")
    try:
        kind, body = _dynamic_message_text(request.user, source, custom_note)
    except (ValueError, Http404) as exc:
        messages.error(request, str(exc) or "Invalid message selection.")
        return redirect("notifications")
    result = send_message(request.user, channel, body, kind=kind, is_automatic=False)
    label = "WhatsApp" if channel == "whatsapp" else "SMS"
    if result.ok:
        messages.success(request, f"{label} sent via {result.provider}.")
    elif result.status == MessageLog.Status.SKIPPED:
        messages.warning(request, f"{label} skipped: {result.error}")
    else:
        messages.error(request, f"{label} failed: {result.error}")
    return redirect("notifications")


def notification_destination(item):
    try:
        url = urlsplit(item.url)
        if url.scheme or url.netloc or url.path != item.url or not url.path.startswith("/"):
            return None
        match = resolve(url.path)
    except (ValueError, Resolver404):
        return None
    if match.url_name == "reminder-detail":
        return item.url if Reminder.objects.filter(pk=match.kwargs["pk"], medicine__user=item.user_id).exists() else None
    if match.url_name == "appointment-detail":
        return item.url if Appointment.objects.filter(pk=match.kwargs["pk"], user=item.user_id).exists() else None
    return item.url if match.url_name in {"inventory", "notifications", "profile"} else None


@login_required
@require_POST
def change(request):
    items = Notification.objects.filter(user=request.user, dismissed=False)
    action = request.POST.get("action")
    if action == "read-all":
        items.update(read=True)
        if request.headers.get("Accept") == "application/json":
            return JsonResponse({"ok": True})
    elif action in {"open", "delete"}:
        try:
            pk = UUID(request.POST.get("id", ""))
        except ValueError as error:
            raise Http404 from error
        item = get_object_or_404(items, pk=pk)
        if action == "open":
            item.read = True
            item.save(update_fields=["read"])
            destination = notification_destination(item)
            if destination:
                return redirect(destination)
            messages.info(request, "The record linked to this notification is no longer available.")
            return redirect("notifications")
        item.dismissed = True
        item.save(update_fields=["dismissed"])
    else:
        raise Http404
    return redirect("notifications")


@login_required
@require_POST
def subscribe(request):
    try:
        data = json.loads(request.body)
        endpoint = data["endpoint"]
        parsed = urlsplit(endpoint)
        host = parsed.hostname
        allowed = host in {"fcm.googleapis.com", "updates.push.services.mozilla.com", "web.push.apple.com"} or (
            host and host.endswith((".notify.windows.com", ".push.apple.com"))
        )
        if (
            parsed.scheme != "https"
            or not allowed
            or parsed.port not in (None, 443)
            or parsed.username
            or parsed.password
            or parsed.fragment
            or len(endpoint) > 600
        ):
            raise ValueError
        if data.get("disable"):
            Subscription.objects.filter(user=request.user, endpoint=endpoint).delete()
            if not Subscription.objects.filter(user=request.user).exists():
                ChannelPreference.objects.filter(user=request.user).update(push=False)
            return JsonResponse({"ok": True})
        public = data["keys"]["p256dh"]
        auth = data["keys"]["auth"]
        if not re.fullmatch(r"[\w-]{87}", public, re.ASCII) or not re.fullmatch(r"[\w-]{22}", auth, re.ASCII):
            raise ValueError
        with transaction.atomic():
            Subscription.objects.update_or_create(
                endpoint=endpoint, user=request.user, defaults={"p256dh": public, "auth": auth}
            )
            ChannelPreference.objects.update_or_create(user=request.user, defaults={"push": True})
    except (TypeError, ValueError, AttributeError, KeyError, IntegrityError):
        return JsonResponse({"error": "Invalid or already registered browser subscription."}, status=400)
    return JsonResponse({"ok": True})


@csrf_exempt
@require_POST
def twilio_webhook(request):
    signature = request.META.get("HTTP_X_TWILIO_SIGNATURE", "")
    url = request.build_absolute_uri()
    if not verify_twilio_signature(url, request.POST.dict(), signature):
        return HttpResponse(status=403)
    sid = request.POST.get("MessageSid", "").strip()
    status = request.POST.get("MessageStatus", "").strip()
    err_code = request.POST.get("ErrorCode", "").strip()
    error = f"Twilio error {err_code}" if err_code else ""
    apply_delivery_status("twilio", sid, status, error=error)
    return HttpResponse(status=204)


@csrf_exempt
@require_http_methods(["GET", "POST"])
def meta_webhook(request):
    if request.method == "GET":
        token = settings.META_WA_VERIFY_TOKEN
        mode = request.GET.get("hub.mode", "")
        verify = request.GET.get("hub.verify_token", "")
        challenge = request.GET.get("hub.challenge", "")
        if token and mode == "subscribe" and hmac.compare_digest(verify, token):
            return HttpResponse(challenge, content_type="text/plain")
        return HttpResponse(status=403)
    if settings.META_WA_APP_SECRET:
        header = request.META.get("HTTP_X_HUB_SIGNATURE_256", "")
        if not verify_meta_signature(request.body, header):
            return HttpResponse(status=403)
    elif not settings.DEBUG:
        return HttpResponse(status=403)
    try:
        payload = json.loads(request.body.decode("utf-8"))
        for entry in payload.get("entry", []):
            for change_item in entry.get("changes", []):
                value = change_item.get("value", {})
                for st in value.get("statuses", []):
                    errors = st.get("errors") or []
                    err_text = errors[0].get("title", "") if errors and isinstance(errors[0], dict) else ""
                    apply_delivery_status("meta", st.get("id", ""), st.get("status", ""), error=err_text)
    except (ValueError, AttributeError, TypeError):
        return JsonResponse({"error": "Invalid payload"}, status=400)
    return JsonResponse({"ok": True})
