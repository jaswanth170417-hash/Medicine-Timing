"""Authenticated encryption for new report bytes. Legacy files remain readable."""
import os
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag
from django.conf import settings
from django.utils.crypto import salted_hmac

PREFIX = b"MedTime-report-v1\0"


def cipher(secret=None):
    key = salted_hmac("medtime.reports.v1", "payload", secret=secret or settings.REPORT_ENCRYPTION_KEY,
                      algorithm="sha256").digest()
    return AESGCM(key)


def seal(data, owner):
    nonce = os.urandom(12)
    return PREFIX + nonce + cipher().encrypt(nonce, data, owner.bytes)


def unseal(data, owner):
    if not data.startswith(PREFIX):
        return data
    payload = data[len(PREFIX):]
    try:
        return cipher().decrypt(payload[:12], payload[12:], owner.bytes)
    except InvalidTag:
        if not settings.REPORT_LEGACY_ENCRYPTION_KEY:
            raise
        return cipher(settings.REPORT_LEGACY_ENCRYPTION_KEY).decrypt(
            payload[:12], payload[12:], owner.bytes
        )
