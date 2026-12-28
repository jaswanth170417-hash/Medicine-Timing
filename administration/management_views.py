import csv
from html import escape
import unicodedata
from io import BytesIO

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_GET, require_http_methods, require_POST
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from accounts.forms import AccountPasswordResetForm
from accounts.models import Preferences, Profile, User
from accounts.views import delete_account_records
from administration.forms import (
    MODULE_PERMISSIONS,
    AccountCreateForm,
    AccountDetailForm,
    AdminSetPasswordForm,
    EmailTemplateForm,
    RolePermissionForm,
    SiteContentForm,
    SiteSettingsForm,
    StaffCreateForm,
    StaffEditForm,
    TestEmailForm,
    TicketReplyForm,
)
from administration.models import (
    AuditLog,
    EmailLog,
    EmailTemplate,
    SiteContent,
    SiteSettings,
    SupportTicket,
    TicketReply,
)
from administration.services import (
    render_email_template,
    schedule_asset_removal,
    send_logged_email,
    store_site_document,
)
from administration.views import require_permission, staff_required
from appointments.models import Appointment
from core.email_backend import brevo_enabled, reset_sender_is_test_only
from core.forms import store_photo
from core.storage import serve
from core.security import over_limit
from medicines.models import Medicine, Schedule
from notifications.models import ChannelPreference, Notification
from reminders.models import Reminder
from reports.models import GeneratedReport, UploadedReport


def account_query(request):
    users = User.objects.select_related("profile")
    query = request.GET.get("q", "").strip()[:150]
    if query:
        users = users.filter(
            Q(email__icontains=query)
            | Q(username__icontains=query)
            | Q(profile__full_name__icontains=query)
        )
    status = request.GET.get("status")
    if status in ("active", "disabled"):
        users = users.filter(is_active=status == "active")
    role = request.GET.get("role")
    if role == "staff":
        users = users.filter(is_staff=True)
    elif role == "member":
        users = users.filter(is_staff=False)
    sorts = {
        "newest": "-date_joined",
        "oldest": "date_joined",
        "email": "email",
        "last-login": F("last_login").desc(nulls_last=True),
    }
    return users.order_by(sorts.get(request.GET.get("sort"), "-date_joined"), "pk")


def ticket_query(request):
    tickets = SupportTicket.objects.all()
    query = request.GET.get("ticket_q", "").strip()[:150]
    if query:
        tickets = tickets.filter(
            Q(subject__icontains=query) | Q(email__icontains=query) | Q(message__icontains=query)
        )
    state = request.GET.get("ticket_state")
    if state in ("open", "resolved"):
        tickets = tickets.filter(resolved=state == "resolved")
    elif state in ("pending", "closed"):
        tickets = tickets.filter(status=state)
    elif state in ("read", "unread"):
        tickets = tickets.filter(is_read=state == "read")
    category = request.GET.get("ticket_category")
    if category in dict(SupportTicket.Category.choices):
        tickets = tickets.filter(category=category)
    return tickets.order_by("resolved", "-created_at", "pk")


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def account_create(request):
    require_permission(request, "accounts.add_user")
    form = AccountCreateForm(request.POST or None)
    status_code = 200
    if request.method == "POST":
        if form.is_valid():
            try:
                with transaction.atomic():
                    new_user = form.save(commit=False)
                    new_user.is_staff = False
                    new_user.is_superuser = False
                    new_user.is_active = form.cleaned_data.get("is_active", True)
                    new_user.save()
                    Profile.objects.create(
                        user=new_user,
                        full_name=form.cleaned_data["full_name"],
                        mobile=form.cleaned_data.get("mobile", ""),
                        consent_at=timezone.now(),
                    )
                    Preferences.objects.create(user=new_user)
                    ChannelPreference.objects.create(user=new_user)
            except IntegrityError:
                form.add_error(None, "An account with this username or email already exists.")
                status_code = 400
            else:
                AuditLog.objects.create(
                    actor=request.user,
                    action=f"Created member account {new_user.pk} ({new_user.email})",
                )
                if form.cleaned_data.get("send_welcome"):
                    subj, body = render_email_template(
                        "welcome",
                        {"name": form.cleaned_data["full_name"], "email": new_user.email},
                        "Welcome to Medicine-Timing",
                        f"Hello {form.cleaned_data['full_name']},\n\nYour Medicine-Timing account is ready.",
                    )
                    send_logged_email(new_user.email, subj, body, template_slug="welcome", sent_by=request.user, fail_silently=True)
                messages.success(request, f"Created member account '{new_user.email}'.")
                return redirect("admin-account-detail", pk=new_user.pk)
        else:
            status_code = 400
    return render(request, "administration/account_create.html", {"form": form}, status=status_code)


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def account_detail(request, pk):
    require_permission(request, "accounts.view_user")
    queryset = User.objects.select_related("profile", "verified")
    if request.method == "POST":
        queryset = queryset.select_for_update(of=("self",))
    account = get_object_or_404(queryset, pk=pk)
    can_edit = not account.is_staff and not account.is_superuser and request.user.has_perm("accounts.change_user")
    can_delete = can_edit and request.user.is_superuser and not account.children.exists()
    profile_obj = getattr(account, "profile", None)
    initial = {
        "full_name": getattr(profile_obj, "full_name", ""),
        "mobile": getattr(profile_obj, "mobile", ""),
        "timezone": getattr(profile_obj, "timezone", ""),
        "language": getattr(profile_obj, "language", ""),
    }
    form = AccountDetailForm(initial=initial)
    password_form = AdminSetPasswordForm(account)
    status_code = 200

    if request.method == "POST":
        if not can_edit:
            raise PermissionDenied
        action = request.POST.get("action", "profile")
        if action == "set_password":
            password_form = AdminSetPasswordForm(account, request.POST)
            if password_form.is_valid():
                password_form.save()
                AuditLog.objects.create(actor=request.user, action=f"Reset password for account {pk}")
                messages.success(request, "Password updated securely.")
                return redirect("admin-account-detail", pk=pk)
            status_code = 400
        elif action == "send_reset_email":
            reset_form = AccountPasswordResetForm({"email": account.email}, sent_by=request.user)
            if reset_form.is_valid():
                reset_form.save(
                    request=request,
                    use_https=request.is_secure(),
                    email_template_name="accounts/reset_email.txt",
                    subject_template_name="accounts/reset_subject.txt",
                )
                if reset_form.sent_count:
                    AuditLog.objects.create(actor=request.user, action=f"Sent password reset email for account {pk}")
                    messages.success(request, f"Password reset email accepted for {account.email}.")
                else:
                    AuditLog.objects.create(actor=request.user, action=f"Password reset email unsuccessful for account {pk}")
                    messages.error(request, "Reset email could not be sent. Check account eligibility and email delivery logs.")
                return redirect("admin-account-detail", pk=pk)
            messages.error(request, "Could not prepare password reset email for this account.")
            status_code = 400
        else:
            form = AccountDetailForm(request.POST)
            if form.is_valid():
                profile, _ = Profile.objects.get_or_create(
                    user=account,
                    defaults={"consent_at": timezone.now()},
                )
                profile.full_name = form.cleaned_data["full_name"]
                update_fields = ["full_name", "updated_at"]
                for field in ("mobile", "timezone", "language"):
                    value = form.cleaned_data.get(field)
                    if value:
                        setattr(profile, field, value)
                        update_fields.append(field)
                profile.save(update_fields=update_fields)
                AuditLog.objects.create(actor=request.user, action=f"Updated account details for {pk}")
                messages.success(request, "Account details saved.")
                return redirect("admin-account-detail", pk=pk)
            status_code = 400

    reminder_counts = dict(
        Reminder.objects.filter(medicine__user=account)
        .values("status")
        .annotate(n=Count("pk"))
        .values_list("status", "n")
    )
    user_activity = {
        "medicines": Medicine.objects.filter(user=account).count(),
        "schedules": Schedule.objects.filter(medicine__user=account).count(),
        "taken": reminder_counts.get("taken", 0),
        "missed": reminder_counts.get("missed", 0),
        "skipped": reminder_counts.get("skipped", 0),
        "appointments": Appointment.objects.filter(user=account).count(),
        "notifications": Notification.objects.filter(user=account).count(),
        "reports": GeneratedReport.objects.filter(user=account).count() + UploadedReport.objects.filter(user=account).count(),
    }
    account_logs = (
        AuditLog.objects.select_related("actor")
        .filter(Q(actor=account) | Q(action__icontains=str(pk)))
        .order_by("-created_at", "-pk")[:10]
    )

    return render(
        request,
        "administration/account.html",
        {
            "account": account,
            "form": form,
            "password_form": password_form,
            "can_edit": can_edit,
            "can_delete": can_delete,
            "user_activity": user_activity,
            "account_logs": account_logs,
        },
        status=status_code,
    )


@staff_required
@require_POST
@transaction.atomic
def account_delete(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    account = get_object_or_404(User.objects.select_for_update(), pk=pk)
    if account.is_staff or account.is_superuser or account.pk == request.user.pk:
        raise PermissionDenied
    if request.POST.get("confirmation") != account.username or account.children.exists():
        messages.error(request, "Type the username exactly. Accounts with linked users cannot be deleted here.")
        return redirect("admin-account-detail", pk=pk)
    delete_account_records(account)
    AuditLog.objects.create(actor=request.user, action=f"Deleted member account {pk}")
    messages.success(request, "Member account deleted.")
    return redirect("admin-accounts")


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def ticket_detail(request, pk):
    require_permission(request, "administration.view_supportticket")
    queryset = SupportTicket.objects.all()
    if request.method == "POST":
        queryset = queryset.select_for_update()
    ticket = get_object_or_404(queryset, pk=pk)
    if request.method == "GET" and not ticket.is_read and request.user.has_perm("administration.change_supportticket"):
        ticket.is_read = True
        ticket.save(update_fields=["is_read", "updated_at"])

    can_change = request.user.has_perm("administration.change_supportticket")
    form = TicketReplyForm(
        request.POST or None,
        initial={"category": ticket.category, "status": ticket.status, "send_email": True},
    )
    status_code = 200
    if request.method == "POST":
        if not can_change:
            raise PermissionDenied
        if form.is_valid():
            ticket.category = form.cleaned_data["category"]
            ticket.status = form.cleaned_data["status"]
            ticket.resolved = ticket.status in {SupportTicket.Status.RESOLVED, SupportTicket.Status.CLOSED}
            ticket.is_read = True
            ticket.save(update_fields=["category", "status", "resolved", "is_read", "updated_at"])

            reply_text = form.cleaned_data["message"].strip()
            if reply_text:
                emailed = False
                if form.cleaned_data.get("send_email"):
                    subj, body = render_email_template(
                        "ticket_reply",
                        {"subject": ticket.subject, "reply": reply_text},
                        f"Re: {ticket.subject}",
                        f"{reply_text}\n\n— Medicine-Timing Support",
                    )
                    emailed = send_logged_email(
                        ticket.email,
                        subj,
                        body,
                        template_slug="ticket_reply",
                        sent_by=request.user,
                        fail_silently=True,
                    )
                TicketReply.objects.create(
                    ticket=ticket,
                    author=request.user,
                    message=reply_text,
                    emailed=emailed,
                )
                AuditLog.objects.create(actor=request.user, action=f"Replied to support ticket {ticket.pk} ({ticket.status})")
                messages.success(request, "Reply saved and ticket updated.")
            else:
                AuditLog.objects.create(actor=request.user, action=f"Updated support ticket {ticket.pk} status to {ticket.status}")
                messages.success(request, "Support ticket updated.")
            return redirect("admin-ticket-detail", pk=pk)
        status_code = 400

    replies = ticket.replies.select_related("author").all()
    user_history = SupportTicket.objects.filter(email__iexact=ticket.email).exclude(pk=ticket.pk).order_by("-created_at")[:10]
    return render(
        request,
        "administration/ticket_detail.html",
        {
            "ticket": ticket,
            "replies": replies,
            "user_history": user_history,
            "form": form,
            "can_change": can_change,
        },
        status=status_code,
    )


@staff_required
@require_POST
@transaction.atomic
def ticket_action(request, pk):
    action = request.POST.get("action")
    require_permission(
        request,
        "administration.delete_supportticket"
        if action == "delete"
        else "administration.change_supportticket",
    )
    ticket = get_object_or_404(SupportTicket.objects.select_for_update(), pk=pk)
    if action == "delete":
        if request.POST.get("confirm") != "1":
            messages.error(request, "Confirm the deletion before continuing.")
            return redirect("admin-support")
        ticket.delete()
        messages.success(request, "Enquiry deleted.")
    elif action in ("read", "unread"):
        ticket.is_read = action == "read"
        ticket.save(update_fields=["is_read", "updated_at"])
        messages.success(request, f"Enquiry marked as {action}.")
    else:
        return HttpResponse(status=400)
    AuditLog.objects.create(actor=request.user, action=f"Support ticket {pk}: {action}")
    return redirect("admin-support")


def safe_cell(value):
    value = str(value)
    if value.lstrip().startswith(("=", "+", "-", "@")) or value.startswith(("\t", "\r", "\n")):
        return "'" + value
    return value


@staff_required
@require_http_methods(["GET"])
def ticket_export(request):
    require_permission(request, "administration.view_supportticket")
    require_permission(request, "administration.export_supportticket")
    output = request.GET.get("format", "csv").lower()
    if output not in {"csv", "xlsx", "pdf"}:
        return HttpResponse("Unknown export format.", status=400)

    headers = ["Received", "Email", "Subject", "Message", "Resolved", "Read"]
    rows = [
        [
            safe_cell(ticket.created_at.isoformat()),
            safe_cell(ticket.email),
            safe_cell(ticket.subject),
            safe_cell(ticket.message),
            "Yes" if ticket.resolved else "No",
            "Yes" if ticket.is_read else "No",
        ]
        for ticket in ticket_query(request).iterator()
    ]

    if output == "csv":
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        writer = csv.writer(response)
        writer.writerow(headers)
        writer.writerows(rows)
    elif output == "xlsx":
        buffer = BytesIO()
        workbook = Workbook(write_only=True)
        sheet = workbook.create_sheet("Enquiries")
        sheet.append(headers)
        for row in rows:
            sheet.append(row)
        workbook.save(buffer)
        response = HttpResponse(
            buffer.getvalue(),
            content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        )
    else:
        buffer = BytesIO()
        styles = getSampleStyleSheet()
        table_rows = [[Paragraph(cell, styles["BodyText"]) for cell in headers]]
        for row in rows:
            table_rows.append([Paragraph(escape(str(cell)[:300]), styles["BodyText"]) for cell in row])
        table = Table(table_rows, colWidths=[115, 130, 120, 240, 60, 50], repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eaf4ff")),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f9fc")]),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        SimpleDocTemplate(buffer, pagesize=landscape(A4), leftMargin=36, rightMargin=36).build(
            [Paragraph("Medicine-Timing Support Enquiries", styles["Title"]), table]
        )
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")

    response["Content-Disposition"] = f'attachment; filename="enquiries.{output}"'
    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = "private, no-store"
    AuditLog.objects.create(actor=request.user, action=f"Exported support enquiries ({output})")
    return response


def _singleton_slot_conflict(instance):
    if instance.published and instance.kind in {"banner", "contact", "footer"}:
        conflict = SiteContent.objects.filter(kind=instance.kind, published=True)
        if instance.pk:
            conflict = conflict.exclude(pk=instance.pk)
        return conflict.exists()
    return False


def _handle_content_uploads(request, form, candidate, existing_image="", existing_doc=""):
    if form.cleaned_data.get("remove_image") and existing_image:
        candidate.image_path = ""
        schedule_asset_removal("site-assets", existing_image)
    if form.cleaned_data.get("image_upload"):
        new_path = store_photo("site-assets", request.user, form.cleaned_data["image_upload"])
        candidate.image_path = new_path
        if existing_image:
            schedule_asset_removal("site-assets", existing_image)

    if form.cleaned_data.get("remove_document") and existing_doc:
        candidate.document_path = ""
        candidate.document_name = ""
        schedule_asset_removal("site-documents", existing_doc)
    if form.cleaned_data.get("document_upload"):
        doc_path, doc_name = store_site_document(form.cleaned_data["document_upload"], request.user)
        candidate.document_path = doc_path
        candidate.document_name = doc_name
        if existing_doc:
            schedule_asset_removal("site-documents", existing_doc)


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def content_list(request):
    require_permission(request, "administration.view_sitecontent")
    entries = SiteContent.objects.all()
    kind = request.GET.get("kind", "")
    if kind in dict(SiteContent.Kind.choices):
        entries = entries.filter(kind=kind)
    published = request.GET.get("published", "")
    if published in ("1", "0"):
        entries = entries.filter(published=published == "1")
    query = request.GET.get("q", "").strip()[:150]
    if query:
        entries = entries.filter(Q(title__icontains=query) | Q(body__icontains=query))
    entries = entries.order_by("kind", "position", "-created_at", "pk")

    form = SiteContentForm()
    status_code = 200
    if request.method == "POST":
        require_permission(request, "administration.add_sitecontent")
        form = SiteContentForm(request.POST, request.FILES)
        if form.is_valid():
            candidate = form.save(commit=False)
            if _singleton_slot_conflict(candidate):
                form.add_error(
                    "published",
                    f"Another {candidate.get_kind_display()} is already published. Unpublish it first.",
                )
                status_code = 400
            else:
                try:
                    _handle_content_uploads(request, form, candidate)
                except ValueError as exc:
                    form.add_error("document_upload", str(exc))
                    status_code = 400
                else:
                    candidate.save()
                    AuditLog.objects.create(
                        actor=request.user,
                        action=f"Created website content '{candidate.title}' ({candidate.kind})",
                    )
                    messages.success(request, "Website content saved.")
                    return redirect("admin-content")
        else:
            status_code = 400

    return render(
        request,
        "administration/content.html",
        {
            "entries": Paginator(entries, 20).get_page(request.GET.get("page")),
            "form": form,
            "kinds": SiteContent.Kind.choices,
            "selected_kind": kind,
            "selected_published": published,
            "query": query,
        },
        status=status_code,
    )


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def content_edit(request, pk):
    require_permission(request, "administration.change_sitecontent")
    entry = get_object_or_404(SiteContent.objects.select_for_update(), pk=pk)
    old_image = entry.image_path
    old_doc = entry.document_path
    form = SiteContentForm(request.POST or None, request.FILES or None, instance=entry)
    status_code = 200
    if request.method == "POST":
        if form.is_valid():
            candidate = form.save(commit=False)
            if _singleton_slot_conflict(candidate):
                form.add_error(
                    "published",
                    f"Another {candidate.get_kind_display()} is already published. Unpublish it first.",
                )
                status_code = 400
            else:
                try:
                    _handle_content_uploads(request, form, candidate, existing_image=old_image, existing_doc=old_doc)
                except ValueError as exc:
                    form.add_error("document_upload", str(exc))
                    status_code = 400
                else:
                    candidate.save()
                    AuditLog.objects.create(
                        actor=request.user,
                        action=f"Updated website content {entry.pk} ({entry.kind})",
                    )
                    messages.success(request, "Website content updated.")
                    return redirect("admin-content")
        else:
            status_code = 400
    return render(
        request,
        "administration/content_edit.html",
        {"entry": entry, "form": form},
        status=status_code,
    )


@staff_required
@require_POST
@transaction.atomic
def content_toggle(request, pk):
    require_permission(request, "administration.change_sitecontent")
    entry = get_object_or_404(SiteContent.objects.select_for_update(), pk=pk)
    target_state = request.POST.get("published") == "1"
    if target_state and not entry.published:
        if _singleton_slot_conflict(SiteContent(pk=entry.pk, kind=entry.kind, published=True)):
            messages.error(
                request,
                f"Another {entry.get_kind_display()} is already published. Unpublish it before publishing this one.",
            )
            return redirect("admin-content")
    if entry.published != target_state:
        entry.published = target_state
        entry.save(update_fields=["published", "updated_at"])
        verb = "Published" if target_state else "Unpublished"
        AuditLog.objects.create(actor=request.user, action=f"{verb} website content {entry.pk}")
        messages.success(request, f"{verb} '{entry.title}'.")
    return redirect("admin-content")


@staff_required
@require_POST
@transaction.atomic
def content_delete(request, pk):
    require_permission(request, "administration.delete_sitecontent")
    entry = get_object_or_404(SiteContent.objects.select_for_update(), pk=pk)
    if request.POST.get("confirm") != "1":
        messages.error(request, "Confirm content deletion before continuing.")
        return redirect("admin-content")
    title = entry.title
    schedule_asset_removal("site-assets", entry.image_path)
    schedule_asset_removal("site-documents", entry.document_path)
    entry.delete()
    AuditLog.objects.create(actor=request.user, action=f"Deleted website content {pk} ({title[:80]})")
    messages.success(request, f"Deleted '{title}'.")
    return redirect("admin-content")


@require_GET
def site_media_image(request, pk):
    entry = get_object_or_404(SiteContent, pk=pk)
    if not entry.image_path or (not entry.published and not request.user.is_staff):
        raise Http404
    return serve("site-assets", entry.image_path, download=False)


@require_GET
def site_media_document(request, pk):
    entry = get_object_or_404(SiteContent, pk=pk)
    if not entry.document_path or (not entry.published and not request.user.is_staff):
        raise Http404
    return serve("site-documents", entry.document_path, download=True, download_name=entry.document_name)


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def website_settings_view(request):
    if request.method == "POST":
        if not (request.user.is_superuser or request.user.has_perm("administration.change_sitesettings")):
            raise PermissionDenied
    else:
        if not (
            request.user.is_superuser
            or request.user.has_perm("administration.view_sitesettings")
            or request.user.has_perm("administration.change_sitesettings")
        ):
            raise PermissionDenied

    settings_obj, _ = SiteSettings.objects.select_for_update().get_or_create(pk=1)
    previous_maintenance = settings_obj.maintenance
    form = SiteSettingsForm(request.POST or None, instance=settings_obj)
    can_edit = request.user.is_superuser or request.user.has_perm("administration.change_sitesettings")
    status_code = 200
    if request.method == "POST":
        if form.is_valid():
            saved = form.save()
            note = "Updated website settings"
            if saved.maintenance != previous_maintenance:
                note += f" (maintenance {'enabled' if saved.maintenance else 'disabled'})"
            AuditLog.objects.create(actor=request.user, action=note)
            messages.success(request, "Website settings saved.")
            return redirect("admin-settings")
        status_code = 400
    return render(
        request,
        "administration/settings.html",
        {"form": form, "settings_obj": settings_obj, "can_edit": can_edit,
         "admin_mfa_required": settings.ADMIN_MFA_REQUIRED or settings_obj.require_admin_2fa},
        status=status_code,
    )


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def staff_management(request):
    if not request.user.is_superuser:
        raise PermissionDenied
    staff_users = (
        User.objects.filter(Q(is_staff=True) | Q(is_superuser=True))
        .select_related("profile")
        .prefetch_related("groups")
        .order_by("-is_superuser", "username")
    )
    groups = Group.objects.annotate(
        member_count=Count("user", distinct=True),
        perm_count=Count("permissions", distinct=True),
    ).order_by("name")
    form = StaffCreateForm()
    status_code = 200
    if request.method == "POST":
        form = StaffCreateForm(request.POST)
        if form.is_valid():
            try:
                with transaction.atomic():
                    staff = form.save(commit=False)
                    staff.is_staff = True
                    staff.is_superuser = form.cleaned_data.get("is_superuser", False)
                    staff.save()
                    staff.groups.set(form.cleaned_data["groups"])
                    full_name = form.cleaned_data.get("full_name") or staff.username
                    Profile.objects.create(
                        user=staff,
                        full_name=full_name,
                        mobile="",
                        consent_at=timezone.now(),
                    )
                    Preferences.objects.create(user=staff)
                    ChannelPreference.objects.create(user=staff)
            except IntegrityError:
                form.add_error(None, "Could not create staff account. Check username and email uniqueness.")
                status_code = 400
            else:
                role_names = ", ".join(staff.groups.values_list("name", flat=True)) or "None"
                AuditLog.objects.create(
                    actor=request.user,
                    action=f"Created staff account {staff.username} (roles: {role_names})",
                )
                messages.success(request, f"Created staff account '{staff.username}'.")
                return redirect("admin-staff")
        else:
            status_code = 400
    return render(
        request,
        "administration/staff.html",
        {
            "staff_users": staff_users,
            "groups": groups,
            "form": form,
            "module_permissions": MODULE_PERMISSIONS,
        },
        status=status_code,
    )


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def staff_edit(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    staff = get_object_or_404(User.objects.select_for_update(), pk=pk)
    if not (staff.is_staff or staff.is_superuser):
        raise PermissionDenied
    is_self = staff.pk == request.user.pk
    initial = {
        "groups": staff.groups.all(),
        "is_active": staff.is_active,
        "is_staff": staff.is_staff,
        "is_superuser": staff.is_superuser,
    }
    form = StaffEditForm(request.POST or None, initial=initial)
    if is_self:
        for field in ("is_active", "is_staff", "is_superuser"):
            form.fields[field].disabled = True
    status_code = 200
    if request.method == "POST":
        if form.is_valid():
            staff.groups.set(form.cleaned_data["groups"])
            if not is_self:
                staff.is_active = form.cleaned_data["is_active"]
                staff.is_staff = form.cleaned_data["is_staff"]
                staff.is_superuser = form.cleaned_data["is_superuser"]
                staff.save(update_fields=["is_active", "is_staff", "is_superuser"])
            role_names = ", ".join(staff.groups.values_list("name", flat=True)) or "None"
            AuditLog.objects.create(
                actor=request.user,
                action=f"Updated staff roles/status for {staff.username} (roles: {role_names})",
            )
            messages.success(request, f"Updated permissions for '{staff.username}'.")
            return redirect("admin-staff")
        status_code = 400
    return render(
        request,
        "administration/staff_edit.html",
        {"staff_member": staff, "form": form, "is_self": is_self},
        status=status_code,
    )


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def role_edit(request, pk):
    if not request.user.is_superuser:
        raise PermissionDenied
    group = get_object_or_404(Group.objects.select_for_update(), pk=pk)
    current = [
        f"{p.content_type.app_label}.{p.codename}"
        for p in group.permissions.select_related("content_type")
    ]
    form = RolePermissionForm(request.POST or None, initial={"permissions": current})
    status_code = 200
    if request.method == "POST":
        if form.is_valid():
            group.permissions.set(form.resolve_permissions())
            AuditLog.objects.create(
                actor=request.user,
                action=f"Updated module permissions for role '{group.name}'",
            )
            messages.success(request, f"Updated permissions for role '{group.name}'.")
            return redirect("admin-staff")
        status_code = 400
    selected_set = set(form["permissions"].value() or [])
    return render(
        request,
        "administration/role_edit.html",
        {
            "group": group,
            "form": form,
            "module_permissions": MODULE_PERMISSIONS,
            "selected_set": selected_set,
        },
        status=status_code,
    )


@staff_required
@require_http_methods(["GET", "POST"])
def email_management(request):
    if not (
        request.user.has_perm("administration.view_emailtemplate")
        or request.user.has_perm("administration.view_emaillog")
    ):
        raise PermissionDenied

    test_form = TestEmailForm(request.POST or None)
    status_code = 200
    if request.method == "POST":
        require_permission(request, "administration.change_emailtemplate")
        if test_form.is_valid():
            recipient = unicodedata.normalize("NFKC", test_form.cleaned_data["recipient"]).casefold()
            # Shared cache: failed deliveries count, too. Never log raw cache identities.
            if (over_limit("admin-test-email-actor", request.user.pk, 5, 600)
                    or over_limit("admin-test-email-recipient", recipient, 3, 600)
                    or over_limit("admin-test-email-global", "all", 50, 3600)):
                response = HttpResponse("Test email limit reached. Try again later.", status=429)
                response["Retry-After"] = "3600"
                return response
            ok = send_logged_email(
                test_form.cleaned_data["recipient"],
                test_form.cleaned_data["subject"],
                test_form.cleaned_data["body"],
                template_slug="smtp_test",
                sent_by=request.user,
                fail_silently=True,
            )
            AuditLog.objects.create(
                actor=request.user,
                action=f"Sent test email to {test_form.cleaned_data['recipient']} ({'sent' if ok else 'failed'})",
            )
            if ok:
                messages.success(request, f"Test email sent to {test_form.cleaned_data['recipient']}.")
            else:
                messages.error(request, "Email delivery failed. Check the email transport settings and delivery logs.")
            return redirect("admin-emails")
        status_code = 400

    logs = EmailLog.objects.select_related("sent_by").all()
    log_q = request.GET.get("q", "").strip()[:150]
    if log_q:
        logs = logs.filter(Q(recipient__icontains=log_q) | Q(subject__icontains=log_q))
    log_status = request.GET.get("status", "")
    if log_status in ("sent", "failed"):
        logs = logs.filter(status=log_status)

    counts = EmailLog.objects.aggregate(
        total=Count("pk"),
        sent=Count("pk", filter=Q(status=EmailLog.Status.SENT)),
        failed=Count("pk", filter=Q(status=EmailLog.Status.FAILED)),
    )
    https_email = settings.EMAIL_BACKEND == "core.email_backend.ResendEmailBackend"
    smtp_info = {
        "backend": settings.EMAIL_BACKEND.rsplit(".", 1)[-1],
        "host": "api.resend.com" if https_email else (settings.SMTP_HOST or settings.EMAIL_HOST),
        "port": 443 if https_email else (settings.EMAIL_PORT if settings.SMTP_HOST else "—"),
        "security": "HTTPS" if https_email else (settings.SMTP_SECURITY.upper() if settings.SMTP_HOST else "—"),
        "from_email": settings.DEFAULT_FROM_EMAIL,
        "credentials_set": (bool(settings.RESEND_API_KEY and settings.RESEND_FROM_EMAIL) if https_email
                            else bool(settings.EMAIL_HOST_USER and settings.EMAIL_HOST_PASSWORD)),
    }
    return render(
        request,
        "administration/emails.html",
        {
            "smtp": smtp_info,
            "brevo_resets": brevo_enabled(),
            "test_reset_sender": reset_sender_is_test_only(),
            "counts": counts,
            "templates": EmailTemplate.objects.all(),
            "logs": Paginator(logs, 20).get_page(request.GET.get("page")),
            "test_form": test_form,
            "query": log_q,
            "selected_status": log_status,
        },
        status=status_code,
    )


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def email_template_edit(request, pk):
    require_permission(request, "administration.change_emailtemplate")
    tpl = get_object_or_404(EmailTemplate.objects.select_for_update(), pk=pk)
    form = EmailTemplateForm(request.POST or None, instance=tpl)
    status_code = 200
    if request.method == "POST":
        if form.is_valid():
            form.save()
            AuditLog.objects.create(actor=request.user, action=f"Updated email template '{tpl.slug}'")
            messages.success(request, f"Saved template '{tpl.name}'.")
            return redirect("admin-emails")
        status_code = 400
    return render(
        request,
        "administration/email_template_edit.html",
        {"template_obj": tpl, "form": form},
        status=status_code,
    )
