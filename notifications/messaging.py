"""Direct backend SMS and WhatsApp messaging for Medicine-Timing.

Supports:
- SMS providers: Twilio, Fast2SMS (India +91), MSG91
- WhatsApp providers: Meta WhatsApp Cloud API, Twilio WhatsApp

No external client app is opened; messages are dispatched over HTTPS directly
from Django using credentials stored in environment variables / `.env`.
"""

import base64
import hashlib
import hmac
import logging
import re
from dataclasses import dataclass

import requests
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core.security import over_limit
from notifications.models import MessageLog

logger = logging.getLogger(__name__)

E164_PATTERN = re.compile(r"^\+[1-9][0-9]{6,14}$")
INDIA_MOBILE_PATTERN = re.compile(r"^[6-9][0-9]{9}$")
PRIVACY_FALLBACK = "Open Medicine-Timing to view your reminder."


class MessagingError(OSError):
    """Sanitized messaging failure containing no API secrets."""


@dataclass(frozen=True)
class DeliveryResult:
    ok: bool
    provider: str
    status: str
    recipient: str
    provider_message_id: str = ""
    error: str = ""
    log: MessageLog | None = None


def active_sms_provider() -> str:
    provider = getattr(settings, "SMS_PROVIDER", "").strip().lower()
    if provider == "twilio" and settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_SMS_FROM:
        return "twilio"
    if provider == "fast2sms" and settings.FAST2SMS_API_KEY:
        return "fast2sms"
    if provider == "msg91" and settings.MSG91_AUTH_KEY and settings.MSG91_TEMPLATE_ID:
        return "msg91"
    return ""


def active_whatsapp_provider() -> str:
    provider = getattr(settings, "WHATSAPP_PROVIDER", "").strip().lower()
    if provider == "meta" and settings.META_WA_TOKEN and settings.META_WA_PHONE_NUMBER_ID:
        return "meta"
    if provider == "twilio" and settings.TWILIO_ACCOUNT_SID and settings.TWILIO_AUTH_TOKEN and settings.TWILIO_WHATSAPP_FROM:
        return "twilio"
    return ""


def sms_enabled() -> bool:
    return bool(active_sms_provider())


def whatsapp_enabled() -> bool:
    return bool(active_whatsapp_provider())


def normalize_phone(raw: str, default_country: str | None = None) -> str:
    """Normalize Indian (+91) and international mobile numbers to E.164.

    Examples:
    - "9876543210" -> "+919876543210" (when default_country is "+91")
    - "098765 43210" -> "+919876543210"
    - "+91 98765-43210" -> "+919876543210"
    - "+1 (415) 555-2671" -> "+14155552671"
    - "0044 7700 900123" -> "+447700900123"
    """
    value = re.sub(r"[\s().-]", "", str(raw or "").strip())
    if not value:
        raise ValueError("Enter a mobile number.")
    if value.startswith("00"):
        value = "+" + value[2:]
    if not value.startswith("+"):
        country = re.sub(r"[^+0-9]", "", default_country or getattr(settings, "DEFAULT_COUNTRY_CODE", "+91"))
        if not country.startswith("+"):
            country = "+" + country
        digits = value.lstrip("0")
        if country == "+91" and INDIA_MOBILE_PATTERN.fullmatch(digits):
            value = f"+91{digits}"
        elif digits.isdigit() and 7 <= len(digits) <= 15:
            # Handle numbers already prefixed with country code like "919876543210".
            if len(digits) == 12 and digits.startswith("91") and INDIA_MOBILE_PATTERN.fullmatch(digits[2:]):
                value = "+" + digits
            else:
                value = country + digits
        else:
            raise ValueError("Enter a valid mobile number with country code (e.g. +919876543210).")
    if not E164_PATTERN.fullmatch(value):
        raise ValueError("Enter a valid international E.164 number (e.g. +919876543210 or +14155552671).")
    if value.startswith("+91") and not INDIA_MOBILE_PATTERN.fullmatch(value[3:]):
        raise ValueError("Enter a valid 10-digit Indian mobile number starting with 6, 7, 8, or 9.")
    return value


def _truncate_message(text: str, limit: int = 480) -> str:
    cleaned = " ".join(str(text or "").strip().splitlines())
    return cleaned if len(cleaned) <= limit else cleaned[: limit - 1].rstrip() + "…"


def build_reminder_message(user, kind: str, title: str, body: str) -> str:
    """Build a dynamic, privacy-aware message from existing reminder/notification data."""
    privacy = getattr(user, "preferences", None)
    telugu = getattr(getattr(user, "profile", None), "language", "") == "te"
    if not privacy or privacy.private_alerts:
        return "వివరాల కోసం Medicine Timing తెరవండి." if telugu else PRIVACY_FALLBACK
    if telugu:
        label = {
            "medicine": "మందు సమయం", "appointment": "డాక్టర్ అపాయింట్‌మెంట్",
            "followup": "తదుపరి సందర్శన", "refill": "మందుల నిల్వ చూడండి",
            "missed": "మోతాదు నమోదు కాలేదు",
        }.get(kind, "గుర్తు చేసే సందేశం")
        return _truncate_message(f"Medicine Timing · {label} · {body}", limit=320)
    label = {
        "medicine": "Medicine reminder",
        "appointment": "Doctor appointment",
        "followup": "Doctor follow-up",
        "refill": "Refill reminder",
        "missed": "Missed dose",
    }.get(kind, title or "Medicine-Timing reminder")
    return _truncate_message(f"Medicine-Timing · {label}: {body}", limit=320)


def _webhook_url(provider: str) -> str:
    base = getattr(settings, "MESSAGING_WEBHOOK_BASE_URL", "").rstrip("/")
    if not base:
        return ""
    return f"{base}/webhooks/messaging/{provider}/"


def _send_twilio(channel: str, recipient: str, body: str) -> str:
    sid = settings.TWILIO_ACCOUNT_SID
    token = settings.TWILIO_AUTH_TOKEN
    sender = settings.TWILIO_WHATSAPP_FROM if channel == "whatsapp" else settings.TWILIO_SMS_FROM
    to_value = recipient if channel != "whatsapp" else (
        recipient if recipient.startswith("whatsapp:") else f"whatsapp:{recipient}"
    )
    if channel == "whatsapp" and not sender.startswith("whatsapp:"):
        sender = f"whatsapp:{sender}"
    endpoint = f"https://api.twilio.com/2010-04-01/Accounts/{sid}/Messages.json"
    payload = {"To": to_value, "From": sender, "Body": body}
    callback = _webhook_url("twilio")
    if callback:
        payload["StatusCallback"] = callback
    try:
        response = requests.post(
            endpoint,
            data=payload,
            auth=(sid, token),
            timeout=settings.MESSAGING_TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException:
        raise MessagingError("Could not reach Twilio API.") from None
    if not 200 <= response.status_code < 300:
        detail = ""
        try:
            err = response.json()
            if isinstance(err, dict) and err.get("message"):
                detail = f": {str(err['message'])[:120]}"
        except ValueError:
            pass
        raise MessagingError(f"Twilio rejected delivery (HTTP {response.status_code}){detail}")
    try:
        data = response.json()
    except ValueError:
        raise MessagingError("Twilio returned an invalid JSON response.") from None
    msg_sid = data.get("sid", "") if isinstance(data, dict) else ""
    if not msg_sid:
        raise MessagingError("Twilio did not confirm message acceptance.")
    return str(msg_sid)


def _send_fast2sms(recipient: str, body: str) -> str:
    if not recipient.startswith("+91"):
        raise MessagingError("Fast2SMS supports Indian (+91) numbers only. Use Twilio or MSG91 for international SMS.")
    number = recipient[3:]
    route = (settings.FAST2SMS_ROUTE or "q").strip().lower()
    payload = {"route": route, "numbers": number, "language": "english"}
    if route == "dlt":
        if not (settings.FAST2SMS_SENDER_ID and settings.FAST2SMS_TEMPLATE_ID):
            raise MessagingError("Configure FAST2SMS_SENDER_ID and FAST2SMS_TEMPLATE_ID for DLT route.")
        payload.update({
            "sender_id": settings.FAST2SMS_SENDER_ID,
            "message": settings.FAST2SMS_TEMPLATE_ID,
            "variables_values": body[:140],
        })
    else:
        payload["message"] = body[:160]
    try:
        response = requests.post(
            "https://www.fast2sms.com/dev/bulkV2",
            headers={"authorization": settings.FAST2SMS_API_KEY, "Content-Type": "application/json"},
            json=payload,
            timeout=settings.MESSAGING_TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException:
        raise MessagingError("Could not reach Fast2SMS API.") from None
    if not 200 <= response.status_code < 300:
        raise MessagingError(f"Fast2SMS rejected delivery (HTTP {response.status_code}).")
    try:
        data = response.json()
    except ValueError:
        raise MessagingError("Fast2SMS returned an invalid JSON response.") from None
    if not isinstance(data, dict) or not data.get("return"):
        msg = str(data.get("message", "Rejected"))[:120] if isinstance(data, dict) else "Rejected"
        raise MessagingError(f"Fast2SMS declined message: {msg}")
    return str(data.get("request_id", ""))


def _send_msg91(recipient: str, body: str) -> str:
    mobile = recipient.lstrip("+")
    payload = {
        "template_id": settings.MSG91_TEMPLATE_ID,
        "recipients": [{"mobiles": mobile, "message": body[:160]}],
    }
    if settings.MSG91_SENDER_ID:
        payload["sender"] = settings.MSG91_SENDER_ID
    try:
        response = requests.post(
            "https://control.msg91.com/api/v5/flow/",
            headers={"authkey": settings.MSG91_AUTH_KEY, "Content-Type": "application/json"},
            json=payload,
            timeout=settings.MESSAGING_TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException:
        raise MessagingError("Could not reach MSG91 API.") from None
    if not 200 <= response.status_code < 300:
        raise MessagingError(f"MSG91 rejected delivery (HTTP {response.status_code}).")
    try:
        data = response.json()
    except ValueError:
        raise MessagingError("MSG91 returned an invalid JSON response.") from None
    if isinstance(data, dict) and data.get("type") == "error":
        raise MessagingError(f"MSG91 declined message: {str(data.get('message', 'Error'))[:120]}")
    return str((data or {}).get("request_id") or (data or {}).get("message") or "")


def _send_meta_whatsapp(recipient: str, body: str) -> str:
    version = settings.META_WA_API_VERSION or "v21.0"
    endpoint = f"https://graph.facebook.com/{version}/{settings.META_WA_PHONE_NUMBER_ID}/messages"
    to_number = recipient.lstrip("+")
    if settings.META_WA_TEMPLATE_NAME:
        payload = {
            "messaging_product": "whatsapp",
            "to": to_number,
            "type": "template",
            "template": {
                "name": settings.META_WA_TEMPLATE_NAME,
                "language": {"code": settings.META_WA_TEMPLATE_LANG or "en_US"},
                "components": [
                    {
                        "type": "body",
                        "parameters": [{"type": "text", "text": body[:300]}],
                    }
                ],
            },
        }
    else:
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to_number,
            "type": "text",
            "text": {"preview_url": False, "body": body[:1000]},
        }
    try:
        response = requests.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {settings.META_WA_TOKEN}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=settings.MESSAGING_TIMEOUT,
            allow_redirects=False,
        )
    except requests.RequestException:
        raise MessagingError("Could not reach Meta WhatsApp Cloud API.") from None
    if not 200 <= response.status_code < 300:
        detail = ""
        try:
            err = response.json().get("error", {})
            if isinstance(err, dict) and err.get("message"):
                detail = f": {str(err['message'])[:120]}"
        except ValueError:
            pass
        raise MessagingError(f"Meta WhatsApp rejected delivery (HTTP {response.status_code}){detail}")
    try:
        data = response.json()
    except ValueError:
        raise MessagingError("Meta WhatsApp returned an invalid JSON response.") from None
    messages = data.get("messages") if isinstance(data, dict) else None
    msg_id = messages[0].get("id", "") if isinstance(messages, list) and messages else ""
    if not msg_id:
        raise MessagingError("Meta WhatsApp did not confirm message acceptance.")
    return str(msg_id)


def send_message(
    user,
    channel: str,
    body: str,
    *,
    kind: str = "manual",
    notification=None,
    is_automatic: bool = False,
    recipient: str | None = None,
) -> DeliveryResult:
    """Send an SMS or WhatsApp message with consent, validation, rate limiting, and audit logging."""
    if channel not in {MessageLog.Channel.SMS, MessageLog.Channel.WHATSAPP}:
        raise ValueError("Unsupported messaging channel.")

    provider = active_whatsapp_provider() if channel == MessageLog.Channel.WHATSAPP else active_sms_provider()
    raw_phone = recipient if recipient is not None else getattr(getattr(user, "profile", None), "mobile", "")
    clean_body = _truncate_message(body, limit=900 if channel == "whatsapp" else 320)

    def _log(status: str, *, target: str = "", msg_id: str = "", error: str = "") -> DeliveryResult:
        entry = MessageLog.objects.create(
            user=user,
            notification=notification,
            channel=channel,
            provider=provider,
            recipient=(target or str(raw_phone or ""))[:24],
            kind=kind[:24],
            body=clean_body,
            status=status,
            provider_message_id=msg_id[:120],
            error=error[:240],
            is_automatic=is_automatic,
        )
        return DeliveryResult(
            ok=status == MessageLog.Status.SENT,
            provider=provider,
            status=status,
            recipient=entry.recipient,
            provider_message_id=entry.provider_message_id,
            error=entry.error,
            log=entry,
        )

    if getattr(user, "role", "") == "child":
        return _log(MessageLog.Status.SKIPPED, error="Child accounts cannot receive external messages.")

    prefs = getattr(user, "channels", None)
    consented = bool(prefs and (prefs.whatsapp if channel == "whatsapp" else prefs.sms))
    if not consented:
        return _log(
            MessageLog.Status.SKIPPED,
            error=f"Recipient has not opted in to {channel.upper()} alerts in Profile settings.",
        )

    if is_automatic and channel == "whatsapp" and provider == "meta" and not settings.META_WA_TEMPLATE_NAME:
        return _log(MessageLog.Status.SKIPPED, error="An approved WhatsApp template is required.")
    if not provider:
        return _log(
            MessageLog.Status.SKIPPED,
            error=f"{channel.upper()} provider is not configured on the server.",
        )

    try:
        normalized = normalize_phone(raw_phone)
    except ValueError as exc:
        return _log(MessageLog.Status.FAILED, error=str(exc))

    if not clean_body:
        return _log(MessageLog.Status.FAILED, target=normalized, error="Message text cannot be empty.")

    limit = settings.MESSAGING_RATE_LIMIT_AUTO if is_automatic else settings.MESSAGING_RATE_LIMIT_MANUAL
    scope = f"msg-{channel}-{'auto' if is_automatic else 'manual'}"
    if over_limit(scope, user.pk, limit, seconds=3600):
        return _log(
            MessageLog.Status.SKIPPED,
            target=normalized,
            error=f"Hourly {channel.upper()} rate limit reached ({limit}/hour).",
        )

    try:
        if channel == MessageLog.Channel.SMS:
            if provider == "twilio":
                msg_id = _send_twilio("sms", normalized, clean_body)
            elif provider == "fast2sms":
                msg_id = _send_fast2sms(normalized, clean_body)
            elif provider == "msg91":
                msg_id = _send_msg91(normalized, clean_body)
            else:
                raise MessagingError("Unsupported SMS provider.")
        else:
            if provider == "meta":
                msg_id = _send_meta_whatsapp(normalized, clean_body)
            elif provider == "twilio":
                msg_id = _send_twilio("whatsapp", normalized, clean_body)
            else:
                raise MessagingError("Unsupported WhatsApp provider.")
    except MessagingError as exc:
        logger.warning("Outbound %s via %s failed: %s", channel, provider, type(exc).__name__)
        return _log(MessageLog.Status.FAILED, target=normalized, error=str(exc))
    except Exception as exc:
        logger.warning("Unexpected %s error (%s)", channel, type(exc).__name__)
        return _log(MessageLog.Status.FAILED, target=normalized, error="Unexpected delivery error.")

    return _log(MessageLog.Status.SENT, target=normalized, msg_id=msg_id)


def verify_twilio_signature(url: str, params: dict, signature: str) -> bool:
    token = settings.TWILIO_AUTH_TOKEN
    if not token or not signature:
        return False
    data = url + "".join(f"{k}{params[k]}" for k in sorted(params))
    digest = hmac.new(token.encode("utf-8"), data.encode("utf-8"), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode("ascii")
    return hmac.compare_digest(expected, signature.strip())


def verify_meta_signature(raw_body: bytes, header: str) -> bool:
    secret = settings.META_WA_APP_SECRET
    if not secret or not header or not header.startswith("sha256="):
        return False
    expected = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header.split("=", 1)[1].strip())


@transaction.atomic
def apply_delivery_status(provider: str, provider_message_id: str, raw_status: str, error: str = "") -> int:
    """Update persisted MessageLog status from provider delivery webhook callbacks."""
    if not provider_message_id:
        return 0
    mapping = {
        "queued": MessageLog.Status.QUEUED,
        "accepted": MessageLog.Status.QUEUED,
        "sending": MessageLog.Status.QUEUED,
        "sent": MessageLog.Status.SENT,
        "delivered": MessageLog.Status.DELIVERED,
        "read": MessageLog.Status.DELIVERED,
        "undelivered": MessageLog.Status.FAILED,
        "failed": MessageLog.Status.FAILED,
    }
    mapped = mapping.get(str(raw_status or "").lower())
    if not mapped:
        return 0
    return MessageLog.objects.filter(
        provider=provider, provider_message_id=provider_message_id
    ).update(status=mapped, error=error[:240], updated_at=timezone.now())
