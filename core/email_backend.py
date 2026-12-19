from email.utils import parseaddr

import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend


class DeliveryError(OSError):
    """A delivery error whose message contains no credentials or message content."""


class ResendDeliveryError(DeliveryError):
    pass


class BrevoDeliveryError(DeliveryError):
    pass


def brevo_enabled():
    # Respect Django's isolated test backend even when the host has live keys.
    if settings.EMAIL_BACKEND in {
        "django.core.mail.backends.locmem.EmailBackend",
        "django.core.mail.backends.dummy.EmailBackend",
    }:
        return False
    return bool(settings.BREVO_API_KEY and settings.BREVO_FROM_EMAIL)


def reset_sender_is_test_only():
    return (
        not brevo_enabled()
        and settings.EMAIL_BACKEND == "core.email_backend.ResendEmailBackend"
        and parseaddr(settings.RESEND_FROM_EMAIL)[1].lower().endswith("@resend.dev")
    )


class HTTPSMailBackend(BaseEmailBackend):
    def send_messages(self, email_messages):
        count = 0
        for message in email_messages or ():
            if not message.recipients():
                continue
            try:
                self._send(message)
            except DeliveryError:
                if not self.fail_silently:
                    raise
            else:
                count += 1
        return count

    def _post(self, headers, payload):
        try:
            response = requests.post(
                self.endpoint, headers=headers, json=payload,
                timeout=settings.EMAIL_TIMEOUT, allow_redirects=False,
            )
        except requests.RequestException:
            raise self.error("Could not reach the HTTPS email provider.") from None
        if not 200 <= response.status_code < 300:
            raise self.error(f"HTTPS email provider rejected delivery (HTTP {response.status_code}).")
        try:
            accepted = response.json()
        except ValueError:
            raise self.error("HTTPS email provider returned an invalid response.") from None
        if not isinstance(accepted, dict) or not accepted.get(self.message_id_field):
            raise self.error("HTTPS email provider did not confirm acceptance.")


class BrevoEmailBackend(HTTPSMailBackend):
    """Send an account message to a single registered mailbox."""

    endpoint = "https://api.brevo.com/v3/smtp/email"
    message_id_field = "messageId"
    error = BrevoDeliveryError

    def _send(self, message):
        if not brevo_enabled():
            raise BrevoDeliveryError("Configure the Brevo API key and verified sender.")
        if len(message.to) != 1 or message.cc or message.bcc or message.attachments:
            raise BrevoDeliveryError("Account messages require one recipient and no attachments.")
        name, address = parseaddr(settings.BREVO_FROM_EMAIL)
        if not address:
            raise BrevoDeliveryError("Invalid Brevo sender.")
        payload = {
            "sender": {"name": name or "Medicine-Timing", "email": address},
            "to": [{"email": message.to[0]}],
            "subject": message.subject,
            "textContent": message.body,
        }
        for alternative, mimetype in getattr(message, "alternatives", ()):
            if mimetype == "text/html":
                payload["htmlContent"] = alternative
        self._post({"api-key": settings.BREVO_API_KEY}, payload)


class ResendEmailBackend(HTTPSMailBackend):
    endpoint = "https://api.resend.com/emails"
    message_id_field = "id"
    error = ResendDeliveryError

    def _send(self, message):
        if not settings.RESEND_API_KEY or not settings.RESEND_FROM_EMAIL:
            raise ResendDeliveryError("Configure the Resend API key and authorized sender.")
        if message.attachments:
            raise ResendDeliveryError("This email backend does not support attachments.")
        payload = {
            "from": settings.RESEND_FROM_EMAIL,
            "to": message.to,
            "subject": message.subject,
        }
        payload["html" if message.content_subtype == "html" else "text"] = message.body
        for alternative, mimetype in getattr(message, "alternatives", ()):
            if mimetype == "text/html":
                payload["html"] = alternative
        for field in ("cc", "bcc", "reply_to"):
            if getattr(message, field):
                payload[field] = getattr(message, field)
        self._post({"Authorization": f"Bearer {settings.RESEND_API_KEY}"}, payload)
