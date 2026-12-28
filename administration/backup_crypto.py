"""Authenticated, versioned backup envelopes; encryption keys never enter backups."""
import os
from io import BytesIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from django.conf import settings
from django.utils.crypto import salted_hmac

PREFIX = b"MedTime-backup-v1\0"
CHUNK = 1024 * 1024
TAG_SIZE = 16
NONCE_SIZE = 12
JSON_KIND = b"J"
POSTGRES_KIND = b"P"
OVERHEAD = len(PREFIX) + 1 + NONCE_SIZE + TAG_SIZE


def backup_key():
    value = settings.BACKUP_ENCRYPTION_KEY
    if (len(value) < 32 or len(set(value)) < 5 or
            value in {settings.SECRET_KEY, settings.REPORT_ENCRYPTION_KEY,
                      settings.REPORT_LEGACY_ENCRYPTION_KEY}):
        raise ValueError("Configure an independent backup encryption key before creating or restoring backups.")
    return salted_hmac("medtime.backup.v1", "payload", secret=value, algorithm="sha256").digest()


def encrypt_stream(source, target, kind):
    if kind not in {JSON_KIND, POSTGRES_KIND}:
        raise ValueError("Unknown backup type.")
    nonce = os.urandom(NONCE_SIZE)
    header = PREFIX + kind + nonce
    encryptor = Cipher(algorithms.AES(backup_key()), modes.GCM(nonce)).encryptor()
    encryptor.authenticate_additional_data(header)
    target.write(header)
    while chunk := source.read(CHUNK):
        target.write(encryptor.update(chunk))
    target.write(encryptor.finalize())
    target.write(encryptor.tag)


def decrypt_stream(source, target, kind):
    """Only publish or consume target after successful authentication."""
    header = source.read(len(PREFIX) + 1 + NONCE_SIZE)
    if len(header) != len(PREFIX) + 1 + NONCE_SIZE or not header.startswith(PREFIX + kind):
        raise ValueError("Incorrect or unsupported backup format.")
    source.seek(0, os.SEEK_END)
    size = source.tell()
    if size < len(header) + TAG_SIZE:
        raise ValueError("Truncated backup.")
    source.seek(size - TAG_SIZE)
    tag = source.read(TAG_SIZE)
    source.seek(len(header))
    decryptor = Cipher(algorithms.AES(backup_key()), modes.GCM(header[-NONCE_SIZE:], tag)).decryptor()
    decryptor.authenticate_additional_data(header)
    remaining = size - len(header) - TAG_SIZE
    try:
        while remaining:
            chunk = source.read(min(CHUNK, remaining))
            if not chunk:
                raise ValueError("Truncated backup.")
            target.write(decryptor.update(chunk))
            remaining -= len(chunk)
        target.write(decryptor.finalize())
    except InvalidTag:
        raise ValueError("Backup authentication failed. Wrong key or damaged backup.") from None


def encrypt_json(payload):
    target = BytesIO()
    encrypt_stream(BytesIO(payload), target, JSON_KIND)
    return target.getvalue()


def decrypt_json(payload):
    target = BytesIO()
    decrypt_stream(BytesIO(payload), target, JSON_KIND)
    return target.getvalue()
