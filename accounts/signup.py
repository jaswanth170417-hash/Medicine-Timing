"""Shared, fail-closed signup challenge for browser and API requests."""
import requests
from django.conf import settings
from django.http.request import split_domain_port

from core.security import client_ip

SITEVERIFY = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


def verify_signup(request, token):
    if not settings.SIGNUP_BOT_PROTECTION:
        return True
    if not settings.TURNSTILE_SITE_KEY or not settings.TURNSTILE_SECRET_KEY:
        return False
    if not isinstance(token, str) or not token or len(token) > 2048:
        return False
    # The provider validates expiry and single use. Both entry points require the
    # same action and an exact hostname from Django's validated Host header.
    hostname, _ = split_domain_port(request.get_host())
    try:
        response = requests.post(
            SITEVERIFY,
            data={"secret": settings.TURNSTILE_SECRET_KEY, "response": token,
                  "remoteip": client_ip(request)},
            timeout=(3, 5), allow_redirects=False,
        )
        if response.status_code != 200:
            return False
        result = response.json()
    except (requests.RequestException, ValueError):
        return False
    return (isinstance(result, dict) and result.get("success") is True
            and result.get("action") == "signup"
            and result.get("hostname") == hostname)
