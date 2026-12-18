import json
import re
from urllib.parse import urlsplit
from uuid import UUID

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import Resolver404, resolve
from django.views.decorators.http import require_POST

from appointments.models import Appointment
from notifications.models import ChannelPreference, Notification, Subscription
from reminders.models import Reminder

def service_worker(request):
    response = FileResponse((settings.BASE_DIR / "static/js/service-worker.js").open("rb"), content_type="text/javascript")
    response["Cache-Control"] = "no-cache"
    response["X-Content-Type-Options"] = "nosniff"
    return response

@login_required
def listing(request):
    items = Notification.objects.filter(user=request.user, dismissed=False)
    return render(request, "notifications/list.html", {"items":items[:150],"vapid":settings.VAPID_PUBLIC_KEY})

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
    elif action in {"open","delete"}:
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
        allowed = host in {"fcm.googleapis.com","updates.push.services.mozilla.com","web.push.apple.com"} or (
            host and host.endswith((".notify.windows.com",".push.apple.com")))
        if (parsed.scheme != "https" or not allowed or parsed.port not in (None,443) or parsed.username
                or parsed.password or parsed.fragment or len(endpoint) > 600):
            raise ValueError
        if data.get("disable"):
            Subscription.objects.filter(user=request.user, endpoint=endpoint).delete()
            if not Subscription.objects.filter(user=request.user).exists():
                ChannelPreference.objects.filter(user=request.user).update(push=False)
            return JsonResponse({"ok":True})
        public = data["keys"]["p256dh"]
        auth = data["keys"]["auth"]
        if not re.fullmatch(r"[\w-]{87}", public, re.ASCII) or not re.fullmatch(r"[\w-]{22}", auth, re.ASCII):
            raise ValueError
        with transaction.atomic():
            Subscription.objects.update_or_create(endpoint=endpoint, user=request.user, defaults={"p256dh":public,"auth":auth})
            ChannelPreference.objects.update_or_create(user=request.user, defaults={"push":True})
    except (TypeError, ValueError, AttributeError, KeyError, IntegrityError):
        return JsonResponse({"error":"Invalid or already registered browser subscription."}, status=400)
    return JsonResponse({"ok":True})
