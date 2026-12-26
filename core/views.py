from django import forms
from django.contrib import messages
from django.conf import settings
from django.http import FileResponse, HttpResponse, StreamingHttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.xmlutils import SimplerXMLGenerator
from django.views.decorators.http import require_GET, require_safe

from django.core.exceptions import ValidationError

from administration.models import SiteContent, SupportTicket
from core.metadata import INDEXABLE_PAGES
from core.security import client_ip, over_limit


class ContactForm(forms.ModelForm):
    class Meta:
        model = SupportTicket
        fields = ["email", "subject", "message"]

    def clean_subject(self):
        subject = self.cleaned_data.get("subject", "")
        if "\r" in subject or "\n" in subject:
            raise ValidationError("Subject must be a single line.")
        return subject


@require_safe
def android_download(request):
    apk = settings.BASE_DIR / "downloads" / "Medicine-Timing-1.0.1.apk"
    return FileResponse(
        apk.open("rb"), as_attachment=True, filename=apk.name,
        content_type="application/vnd.android.package-archive",
    )


ANDROID_PREVIEW_FILENAME = "Medicine-Timing-1.2.5.apk"
ANDROID_PREVIEW_URL = (
    "https://github.com/jaswanth170417-hash/Medicine-Timing/releases/download/"
    f"v1.2.5/{ANDROID_PREVIEW_FILENAME}"
)


@require_safe
def android_preview(request):
    """Stream the v1.2.5 APK from our own origin so mobile browsers download reliably."""
    import requests

    local_apk = settings.BASE_DIR / "downloads" / ANDROID_PREVIEW_FILENAME
    if local_apk.is_file():
        return FileResponse(
            local_apk.open("rb"),
            as_attachment=True,
            filename=ANDROID_PREVIEW_FILENAME,
            content_type="application/vnd.android.package-archive",
        )

    headers = {}
    if request.META.get("HTTP_RANGE"):
        headers["Range"] = request.META["HTTP_RANGE"]

    try:
        upstream = requests.get(
            ANDROID_PREVIEW_URL,
            headers=headers,
            stream=True,
            allow_redirects=True,
            timeout=(10, 60),
        )
    except requests.RequestException:
        return redirect(ANDROID_PREVIEW_URL)

    if upstream.status_code not in (200, 206):
        upstream.close()
        return redirect(ANDROID_PREVIEW_URL)

    if request.method == "HEAD":
        response = HttpResponse(status=upstream.status_code)
        content_length = upstream.headers.get("Content-Length")
        upstream.close()
    else:
        content_length = upstream.headers.get("Content-Length")

        def stream():
            try:
                for chunk in upstream.iter_content(chunk_size=262144):
                    if chunk:
                        yield chunk
            finally:
                upstream.close()

        response = StreamingHttpResponse(
            stream(),
            status=upstream.status_code,
            content_type="application/vnd.android.package-archive",
        )

    response["Content-Type"] = "application/vnd.android.package-archive"
    response["Content-Disposition"] = f'attachment; filename="{ANDROID_PREVIEW_FILENAME}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "no-transform"
    if content_length:
        response["Content-Length"] = content_length
    for hdr in ("Content-Range", "Accept-Ranges"):
        if upstream.headers.get(hdr):
            response[hdr] = upstream.headers[hdr]
    return response


def home(request, page=None):
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        if over_limit("support", client_ip(request), 5, 900):
            return error(request, 429, "Too many requests. Try again shortly.")
        ticket = form.save(commit=False)
        ticket.category = SupportTicket.Category.CONTACT
        ticket.status = SupportTicket.Status.OPEN
        ticket.save()
        messages.success(request, "Your message was sent to support.")
        return redirect(reverse("contact" if page == "contact" else "home") + "#contact")
    return render(request, "public/home.html", {"form": form, "page": page})

def error(request, code, title):
    return render(request,"public/error.html",{"code":code,"title":title},status=code)

def bad_request(request, exception):
    return error(request,400,"We could not read that request.")

def forbidden(request, exception=None, reason=""):
    return error(request,403,"You do not have access to that page.")

def not_found(request, exception):
    return error(request,404,"That page could not be found.")

def unavailable(request):
    return error(request, 500, "Something went wrong. Try again shortly.")


@require_GET
def robots_txt(request):
    sitemap_url = request.build_absolute_uri(reverse("sitemap-xml"))
    lines = [
        "User-agent: *",
        "Allow: /",
        "Disallow: /admin/",
        "Disallow: /admin-dashboard/",
        "Disallow: /django-admin/",
        "Disallow: /api/",
        "Disallow: /identity/",
        "Disallow: /dashboard/",
        "Disallow: /medicines/",
        "Disallow: /reminders/",
        "Disallow: /appointments/",
        "Disallow: /calendar/",
        "Disallow: /inventory/",
        "Disallow: /reports/",
        "Disallow: /notifications/",
        "Disallow: /profile/",
        "Disallow: /password/",
        f"Sitemap: {sitemap_url}",
    ]
    response = HttpResponse("\n".join(lines) + "\n", content_type="text/plain; charset=utf-8")
    response["Cache-Control"] = "public, max-age=3600"
    return response


@require_GET
def sitemap_xml(request):
    latest = SiteContent.objects.filter(published=True).order_by("-updated_at").values_list("updated_at", flat=True).first()
    lastmod = timezone.localdate(latest).isoformat() if latest else timezone.localdate().isoformat()
    response = HttpResponse(content_type="application/xml; charset=utf-8")
    xml = SimplerXMLGenerator(response, "utf-8")
    xml.startDocument()
    xml.startElement("urlset", {"xmlns": "http://www.sitemaps.org/schemas/sitemap/0.9"})
    for route in INDEXABLE_PAGES:
        priority = "1.0" if route == "home" else ("0.4" if route in {"privacy", "terms"} else "0.8")
        changefreq = "weekly" if route in {"home", "features", "faq"} else "monthly"
        xml.startElement("url", {})
        xml.startElement("loc", {})
        xml.characters(request.build_absolute_uri(reverse(route)))
        xml.endElement("loc")
        xml.startElement("lastmod", {})
        xml.characters(lastmod)
        xml.endElement("lastmod")
        xml.startElement("changefreq", {})
        xml.characters(changefreq)
        xml.endElement("changefreq")
        xml.startElement("priority", {})
        xml.characters(priority)
        xml.endElement("priority")
        xml.endElement("url")
    xml.endElement("urlset")
    xml.endDocument()
    response["Cache-Control"] = "public, max-age=3600"
    return response


def google_site_verification(request):
    from pathlib import Path

    from django.http import FileResponse

    verification_file = Path(__file__).with_name("googlee60c54774c664e44.html")
    return FileResponse(verification_file.open("rb"), content_type="text/html; charset=utf-8")
