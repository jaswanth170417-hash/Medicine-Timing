import requests
from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend


class ResendDeliveryError(OSError):
    """A delivery error whose message contains no credentials or message content."""


class ResendEmailBackend(BaseEmailBackend):
    endpoint = "https://api.resend.com/emails"

    def send_messages(self, email_messages):
        count = 0
        for message in email_messages or ():
            if not message.recipients():
                continue
            try:
                self._send(message)
            except ResendDeliveryError:
                if not self.fail_silently:
                    raise
            else:
                count += 1
        return count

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
        try:
            response = requests.post(
                self.endpoint,
                headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}"},
                json=payload,
                timeout=settings.EMAIL_TIMEOUT,
                allow_redirects=False,
            )
        except requests.RequestException:
            raise ResendDeliveryError("Could not reach the HTTPS email provider.") from None
        if not 200 <= response.status_code < 300:
            raise ResendDeliveryError(f"HTTPS email provider rejected delivery (HTTP {response.status_code}).")
        try:
            accepted = response.json()
        except ValueError:
            raise ResendDeliveryError("HTTPS email provider returned an invalid response.") from None
        if not isinstance(accepted, dict) or not accepted.get("id"):
            raise ResendDeliveryError("HTTPS email provider did not confirm acceptance.")
