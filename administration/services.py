from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from administration.models import EmailLog, EmailTemplate
from core.storage import remove, save

ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".csv"}
DOCUMENT_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".csv": "text/csv",
}


def sanitize_header_text(value, limit=200):
    return " ".join(str(value).splitlines()).strip()[:limit]


def render_email_template(slug, context, fallback_subject, fallback_body):
    tpl = EmailTemplate.objects.filter(slug=slug, is_active=True).first()
    subject = tpl.subject if tpl else fallback_subject
    body = tpl.body if tpl else fallback_body
    for key, value in context.items():
        token = "{{ " + str(key) + " }}"
        subject = subject.replace(token, str(value))
        body = body.replace(token, str(value))
    return sanitize_header_text(subject, 200), body


def send_logged_email(recipient, subject, body, *, template_slug="", sent_by=None,
                      fail_silently=False, from_email=None, html_message=None, connection=None):
    safe_subject = sanitize_header_text(subject, 200)
    try:
        count = send_mail(
            subject=safe_subject,
            message=body,
            from_email=from_email or settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
            html_message=html_message,
            connection=connection,
        )
        if not count:
            raise OSError("The email backend accepted no messages.")
    except Exception as exc:
        EmailLog.objects.create(
            recipient=recipient,
            subject=safe_subject,
            template_slug=template_slug,
            status=EmailLog.Status.FAILED,
            error_detail=type(exc).__name__[:240],
            sent_by=sent_by,
        )
        if not fail_silently:
            raise
        return False
    EmailLog.objects.create(
        recipient=recipient,
        subject=safe_subject,
        template_slug=template_slug,
        status=EmailLog.Status.SENT,
        sent_by=sent_by,
    )
    return True


def store_site_document(uploaded_file, owner):
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise ValueError("Upload a PDF, TXT, or CSV document.")
    if not uploaded_file.size or uploaded_file.size > 5 * 1024 * 1024:
        raise ValueError("Use a non-empty document up to 5 MB.")
    data = uploaded_file.read()
    if suffix == ".pdf":
        if not data.startswith(b"%PDF-") or b"%%EOF" not in data[-2048:]:
            raise ValueError("The uploaded PDF file is invalid.")
        try:
            reader = PdfReader(BytesIO(data), strict=True)
            if reader.is_encrypted or not 1 <= len(reader.pages) <= 200:
                raise ValueError
            if any(key in reader.root_object for key in ("/OpenAction", "/AA", "/AcroForm")):
                raise ValueError
            names = reader.root_object.get("/Names")
            if names and any(k in names.get_object() for k in ("/JavaScript", "/EmbeddedFiles")):
                raise ValueError
        except (PyPdfError, ValueError, TypeError, KeyError, IndexError, OSError, AttributeError, RecursionError):
            raise ValueError("Upload a valid, unencrypted, non-interactive PDF of up to 200 pages.") from None
    uploaded_file.seek(0)
    content_type = DOCUMENT_CONTENT_TYPES[suffix]
    stored_path = save("site-documents", owner.pk, uploaded_file, suffix.lstrip("."), content_type)
    clean_name = Path(uploaded_file.name).name[:150]
    return stored_path, clean_name


def schedule_asset_removal(bucket, path):
    if path:
        transaction.on_commit(lambda b=bucket, p=path: remove(b, p), robust=True)
