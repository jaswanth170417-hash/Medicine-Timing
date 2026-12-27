from django.templatetags.static import static
from django.urls import reverse
from django.utils.html import format_html, json_script
from django.utils.safestring import SafeString

from administration.content import site_settings

PAGES = {
    "home": (
        "Medicine-Timing — Medication and appointment reminders",
        "Medicine-Timing helps you organize your medicines, review daily dosage schedules, track refills, and keep track of doctor appointments.",
    ),
    "features": ("Features", "Explore Medicine-Timing medicine reminders, appointment scheduling, refill tracking and reports."),
    "about": ("About Medicine-Timing", "Learn how Medicine-Timing helps you organize prescribed medicines and appointments in one place."),
    "how-it-works": ("How Medicine-Timing works", "See how to enter a medicine schedule, set reminders and track your activity."),
    "faq": ("Frequently asked questions", "Find answers about Medicine-Timing reminders, medication history and account settings."),
    "contact": ("Contact support", "Send a question about your Medicine-Timing account or report a website issue."),
    "privacy": ("Privacy policy", "Read how Medicine-Timing handles account and medication information."),
    "terms": ("Terms and conditions", "Read the terms for using Medicine-Timing."),
    "login": ("Sign in", "Sign in to review your medication schedule and upcoming appointments."),
    "register": ("Create an account", "Create your Medicine-Timing account to start organizing your medicines and appointments."),
    "dashboard": ("Health overview", "Review your scheduled reminders and recent activity."),
    "medicines": ("My medicines", "Manage your medicine records and reminder schedules."),
    "reminders": ("Medicine reminders", "Review your medication reminders and recorded doses."),
    "appointments": ("Appointments", "Review and manage upcoming appointments."),
    "calendar": ("Healthcare calendar", "See medicine reminders and appointments on your calendar."),
    "inventory": ("Refill management", "Review your medicine supply and refill history."),
    "reports": ("Reports and analytics", "Review and export your health activity."),
    "notifications": ("Notifications", "Review reminders and account notifications."),
    "profile": ("My profile", "Manage your account details and preferences."),
}
PUBLIC_PAGES = ("home", "features", "about", "how-it-works", "faq", "contact", "privacy", "terms", "login", "register")
INDEXABLE_PAGES = ("home", "features", "about", "how-it-works", "faq", "contact", "privacy", "terms")


def _safe_json_ld(payload, nonce):
    # Django's json_script escapes HTML-significant characters in JSON data.
    # Reuse its trusted output, changing only the fixed opening tag for JSON-LD.
    script = json_script(payload)
    opening = '<script type="application/json">'
    if not script.startswith(opening):
        raise ValueError("Unexpected JSON script format")
    # The remainder is solely framework-escaped JSON and its closing script tag.
    return format_html('<script type="application/ld+json" nonce="{}">{}',
                       nonce, SafeString(script[len(opening):]))  # nosec B703


def page_metadata(request):
    route = request.resolver_match.url_name if request.resolver_match else None
    title, description = PAGES.get(route, ("", ""))
    settings = site_settings(request)
    brand = settings.name if settings else "Medicine-Timing"
    if route == "home":
        if settings and settings.home_title:
            title = f"{settings.home_title} | {brand}"
        else:
            title = f"{brand} | Medication & Appointment Reminders"
        if settings and settings.home_description:
            description = settings.home_description
    else:
        title = f"{title} | {brand}" if title else brand
    metadata = {"title": title, "description": description, "indexable": False}
    if route in PUBLIC_PAGES and not request.user.is_authenticated:
        canonical = request.build_absolute_uri(reverse(route))
        image = request.build_absolute_uri(static("images/social-preview.png"))
        indexable = route in INDEXABLE_PAGES
        metadata.update(canonical=canonical, image=image, indexable=indexable)
        if indexable:
            home_url = request.build_absolute_uri(reverse("home"))
            graph = [
                {
                    "@context": "https://schema.org",
                    "@type": "WebSite",
                    "name": brand,
                    "alternateName": ["Medicine Timing", "MedTime"],
                    "url": home_url,
                    "description": description,
                },
                {
                    "@context": "https://schema.org",
                    "@type": "WebApplication",
                    "name": brand,
                    "url": home_url,
                    "applicationCategory": "HealthApplication",
                    "operatingSystem": "Web",
                    "description": description,
                    "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
                },
            ]
            if route == "home":
                metadata["json_ld"] = _safe_json_ld(graph, getattr(request, "csp_nonce", ""))
            else:
                metadata["json_ld"] = _safe_json_ld(
                    {
                        "@context": "https://schema.org",
                        "@type": "WebPage",
                        "name": title,
                        "url": canonical,
                        "description": description,
                        "isPartOf": {"@type": "WebSite", "name": brand, "url": home_url},
                    }, getattr(request, "csp_nonce", "")
                )
    return {"metadata": metadata}
