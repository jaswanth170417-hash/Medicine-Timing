from administration.models import SiteContent, SiteSettings


def site_settings(request):
    if not hasattr(request, "_medicine_site_settings"):
        request._medicine_site_settings = SiteSettings.objects.filter(pk=1).first()
    return request._medicine_site_settings


class MaintenanceMode:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (not request.path_info.startswith(("/admin", "/django-admin/", "/static/", "/logout/"))
                and not request.user.is_staff):
            settings = site_settings(request)
            if settings and settings.maintenance:
                from django.http import HttpResponse
                response = HttpResponse("Medicine-Timing is temporarily unavailable. Please try again later.",
                                        content_type="text/plain; charset=utf-8", status=503)
                response["Retry-After"] = "300"
                response["Cache-Control"] = "no-store"
                return response
        return self.get_response(request)


def public_content(request):
    route = request.resolver_match.url_name if request.resolver_match else None
    settings = site_settings(request)
    if route not in {"home", "about", "features", "how-it-works", "contact", "faq", "privacy", "terms"}:
        return {"website_settings":settings}
    entries = list(SiteContent.objects.filter(published=True).order_by("position", "pk"))
    return {
        "website_settings": settings,
        "site_banner": next((entry for entry in entries if entry.kind == "banner"), None),
        "site_contact": next((entry for entry in entries if entry.kind == "contact"), None),
        "site_footer": next((entry for entry in entries if entry.kind == "footer"), None),
        "site_faqs": [entry for entry in entries if entry.kind == "faq"],
        "site_sections": [entry for entry in entries if entry.kind == "page" and entry.page == route],
    }
