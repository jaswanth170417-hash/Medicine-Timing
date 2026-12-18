from pathlib import Path

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from administration.models import EmailLog, EmailTemplate
from core.storage import remove, save

ALLOWED_DOCUMENT_EXTENSIONS = {".pdf", ".txt", ".csv"}
DOCUMENT_CONTENT_TYPES = {
    ".pdf": "application/pdf",
    ".txt": "text/plain",
    ".csv": "text/csv",
}


def render_email_template(slug, context, fallback_subject, fallback_body):
    tpl = EmailTemplate.objects.filter(slug=slug, is_active=True).first()
    subject = tpl.subject if tpl else fallback_subject
    body = tpl.body if tpl else fallback_body
    for key, value in context.items():
        token = "{{ " + str(key) + " }}"
        subject = subject.replace(token, str(value))
        body = body.replace(token, str(value))
    return subject[:200], body


def send_logged_email(recipient, subject, body, *, template_slug="", sent_by=None, fail_silently=False):
    try:
        send_mail(
            subject=subject[:200],
            message=body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[recipient],
            fail_silently=False,
        )
    except Exception as exc:
        EmailLog.objects.create(
            recipient=recipient,
            subject=subject[:200],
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
        subject=subject[:200],
        template_slug=template_slug,
        status=EmailLog.Status.SENT,
        sent_by=sent_by,
    )
    return True


def store_site_document(uploaded_file, owner):
    suffix = Path(uploaded_file.name).suffix.lower()
    if suffix not in ALLOWED_DOCUMENT_EXTENSIONS:
        raise ValueError("Upload a PDF, TXT, or CSV document.")
    if uploaded_file.size > 5 * 1024 * 1024:
        raise ValueError("Use a document up to 5 MB.")
    if suffix == ".pdf":
        head = uploaded_file.read(5)
        uploaded_file.seek(0)
        if head != b"%PDF-":
            raise ValueError("The uploaded PDF file is invalid.")
    content_type = DOCUMENT_CONTENT_TYPES[suffix]
    stored_path = save("site-documents", owner.pk, uploaded_file, suffix.lstrip("."), content_type)
    clean_name = Path(uploaded_file.name).name[:150]
    return stored_path, clean_name


def schedule_asset_removal(bucket, path):
    if path:
        transaction.on_commit(lambda b=bucket, p=path: remove(b, p), robust=True)
