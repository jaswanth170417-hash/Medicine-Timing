from django.templatetags.static import static
from django.urls import reverse

PAGES = {
    'home': ('Medication and appointment reminders', 'Organize your medicines, review your schedule and keep track of upcoming appointments with MedTime.'),
    'features': ('Features', 'Explore medicine reminders, appointment scheduling, refill tracking and reports.'),
    'about': ('About MedTime', 'Learn how MedTime helps you organize prescribed medicines and appointments in one place.'),
    'how-it-works': ('How MedTime works', 'See how to enter a medicine schedule, set reminders and track your activity.'),
    'faq': ('Frequently asked questions', 'Find answers about reminders, medication history and account settings.'),
    'contact': ('Contact support', 'Send a question about your MedTime account or report a website issue.'),
    'privacy': ('Privacy policy', 'Read how MedTime handles account and medication information.'),
    'terms': ('Terms and conditions', 'Read the terms for using MedTime.'),
    'login': ('Sign in', 'Sign in to review your medication schedule and upcoming appointments.'),
    'register': ('Create an account', 'Create your MedTime account to start organizing your medicines and appointments.'),
    'dashboard': ('Health overview', 'Review your scheduled reminders and recent activity.'),
    'medicines': ('My medicines', 'Manage your medicine records and reminder schedules.'),
    'reminders': ('Medicine reminders', 'Review your medication reminders and recorded doses.'),
    'appointments': ('Appointments', 'Review and manage upcoming appointments.'),
    'calendar': ('Healthcare calendar', 'See medicine reminders and appointments on your calendar.'),
    'inventory': ('Refill management', 'Review your medicine supply and refill history.'),
    'reports': ('Reports and analytics', 'Review and export your health activity.'),
    'notifications': ('Notifications', 'Review reminders and account notifications.'),
    'profile': ('My profile', 'Manage your account details and preferences.'),
}
PUBLIC_PAGES = ('home', 'features', 'about', 'how-it-works', 'faq', 'contact', 'privacy', 'terms', 'login', 'register')


def page_metadata(request):
    route = request.resolver_match.url_name if request.resolver_match else None
    title, description = PAGES.get(route, ("", ""))
    title = f"{title} | MedTime" if title else "MedTime"
    metadata = {"title": title, "description": description}
    if route in PUBLIC_PAGES and not request.user.is_authenticated:
        metadata.update(
            canonical=request.build_absolute_uri(reverse(route)),
            image=request.build_absolute_uri(static("images/social-preview.png")),
        )
    return {"metadata": metadata}
