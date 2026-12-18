from django.contrib.admin import site
from functools import wraps

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q
from core.metadata import PUBLIC_PAGES
from django.http import HttpResponseBadRequest
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from accounts.models import User
from administration.forms import AnnouncementForm
from administration.models import Announcement, AuditLog, JobRun, SupportTicket
from appointments.models import AppointmentReminder
from notifications.models import Notification
from reminders.models import Reminder

def operations(request):
    if not request.user.has_perm("administration.view_jobrun"):
        raise PermissionDenied
    AuditLog.objects.create(actor=request.user, action="Viewed aggregate service statistics")
    return render(request,"admin/operations.html",{**site.each_context(request),"totals":service_totals()})


def service_totals():
    users = User.objects.aggregate(total=Count("pk"), active=Count("pk", filter=Q(is_active=True)))
    tickets = SupportTicket.objects.aggregate(total=Count("pk"), open=Count("pk", filter=Q(resolved=False)))
    return [
        ("Registered accounts", users["total"]),
        ("Active accounts", users["active"]),
        ("Disabled accounts", users["total"] - users["active"]),
        ("Total enquiries", tickets["total"]),
        ("Open enquiries", tickets["open"]),
        ("Public pages", len(PUBLIC_PAGES)),
        ("In-app notifications created",Notification.objects.count()),
        ("Email notifications sent",Notification.objects.filter(email_sent=True).count()),
        ("Browser notifications accepted by provider",Notification.objects.filter(push_sent=True).count()),
        ("Appointment notifications created",AppointmentReminder.objects.filter(delivered_at__isnull=False).count()),
    ]


def staff_required(view):
    @login_required(login_url="admin-login")
    @wraps(view)
    def checked(request, *args, **kwargs):
        if not request.user.is_staff:
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return checked


def require_permission(request, permission):
    if not request.user.has_perm(permission):
        raise PermissionDenied


def dashboard_context(request):
    user = request.user
    query = request.GET.get("q", "").strip()[:150]
    context = {"query": query}
    if user.has_perm("accounts.view_user"):
        from administration.management_views import account_query
        accounts = account_query(request)
        context["accounts"] = Paginator(accounts, 20).get_page(request.GET.get("account_page"))
    if user.has_perm("administration.view_supportticket"):
        from administration.management_views import ticket_query
        tickets = ticket_query(request)
        context["tickets"] = Paginator(tickets, 10).get_page(request.GET.get("ticket_page"))
    if user.has_perm("administration.view_announcement"):
        announcements = Announcement.objects.order_by("published", "-created_at", "pk")
        context["announcements"] = Paginator(announcements, 10).get_page(request.GET.get("announcement_page"))
        context["announcement_form"] = AnnouncementForm()
    if user.has_perm("administration.view_jobrun"):
        context["totals"] = service_totals()
        counts = dict(Reminder.objects.order_by().values("status").annotate(
            total=Count("pk")
        ).values_list("status", "total"))
        context["reminder_counts"] = [(label, counts.get(status, 0))
                                      for status, label in Reminder.Status.choices]
        context["jobs"] = JobRun.objects.order_by("job")
    if user.has_perm("administration.view_auditlog"):
        audit = AuditLog.objects.select_related("actor").order_by("-created_at", "-pk")
        context["audit"] = Paginator(audit, 25).get_page(request.GET.get("audit_page"))
    return context


SECTION_PAGES = {
    "accounts": ("accounts.view_user", "User management"),
    "support": ("administration.view_supportticket", "Support tickets"),
    "announcements": ("administration.view_announcement", "Announcements"),
    "jobs": ("administration.view_jobrun", "Reminder activity and jobs"),
    "audit": ("administration.view_auditlog", "Audit log"),
}


@staff_required
def dashboard(request, section=None):
    if section:
        permission, title = SECTION_PAGES[section]
        require_permission(request, permission)
    else:
        title = "Admin Dashboard"
    context = dashboard_context(request)
    context.update(section=section, page_title=title)
    return render(request, "administration/dashboard.html", context)


def return_to(section):
    return redirect(reverse("admin-dashboard") + "#" + section)


@staff_required
@require_POST
@transaction.atomic
def account_status(request, pk):
    require_permission(request, "accounts.change_user")
    value = request.POST.get("active")
    if value not in {"0", "1"}:
        return HttpResponseBadRequest("Choose a valid account status.")
    account = get_object_or_404(User.objects.select_for_update(), pk=pk)
    if account.is_staff or account.is_superuser or account == request.user:
        raise PermissionDenied
    active = value == "1"
    if account.is_active != active:
        account.is_active = active
        account.save(update_fields=["is_active"])
        action = "Enabled" if active else "Disabled"
        AuditLog.objects.create(actor=request.user, action=f"{action} account {account.pk}")
        messages.success(request, f"{action} account.")
    return return_to("accounts")


@staff_required
@require_POST
@transaction.atomic
def ticket_status(request, pk):
    require_permission(request, "administration.change_supportticket")
    value = request.POST.get("resolved")
    if value not in {"0", "1"}:
        return HttpResponseBadRequest("Choose a valid ticket status.")
    ticket = get_object_or_404(SupportTicket.objects.select_for_update(), pk=pk)
    resolved = value == "1"
    if ticket.resolved != resolved:
        ticket.resolved = resolved
        ticket.save(update_fields=["resolved", "updated_at"])
        action = "Resolved" if resolved else "Reopened"
        AuditLog.objects.create(actor=request.user, action=f"{action} support ticket {ticket.pk}")
        messages.success(request, f"{action} support ticket.")
    return return_to("support")


@staff_required
@require_POST
@transaction.atomic
def announcement_create(request):
    require_permission(request, "administration.add_announcement")
    form = AnnouncementForm(request.POST)
    if not form.is_valid():
        context = dashboard_context(request)
        context["announcement_form"] = form
        messages.error(request, "Check the announcement fields.")
        return render(request, "administration/dashboard.html", context, status=400)
    draft = form.save()
    AuditLog.objects.create(actor=request.user, action=f"Created announcement draft {draft.pk}")
    messages.success(request, "Announcement draft saved.")
    return return_to("announcements")


@staff_required
@require_POST
@transaction.atomic
def announcement_publish(request, pk):
    require_permission(request, "administration.change_announcement")
    announcement = get_object_or_404(Announcement.objects.select_for_update(), pk=pk)
    if not announcement.published:
        announcement.published = True
        announcement.save(update_fields=["published", "updated_at"])
        AuditLog.objects.create(actor=request.user, action=f"Published announcement {announcement.pk}")
        messages.success(request, "Announcement published. It will appear in notification centers after the next reconciliation.")
    return return_to("announcements")
