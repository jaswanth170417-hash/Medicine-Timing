import csv

from django import forms
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from accounts.models import Profile, User
from accounts.views import delete_account_records
from administration.models import AuditLog, SupportTicket
from administration.views import require_permission, staff_required


class AccountNameForm(forms.Form):
    full_name = forms.CharField(max_length=150)


def account_query(request):
    users = User.objects.select_related("profile")
    query = request.GET.get("q", "").strip()[:150]
    if query:
        users = users.filter(Q(email__icontains=query) | Q(username__icontains=query) |
                             Q(profile__full_name__icontains=query))
    status = request.GET.get("status")
    if status in ("active", "disabled"):
        users = users.filter(is_active=status == "active")
    sorts = {"newest":"-date_joined", "oldest":"date_joined", "email":"email", "last-login":F("last_login").desc(nulls_last=True)}
    return users.order_by(sorts.get(request.GET.get("sort"), "-date_joined"), "pk")


def ticket_query(request):
    tickets = SupportTicket.objects.all()
    query = request.GET.get("ticket_q", "").strip()[:150]
    if query:
        tickets = tickets.filter(Q(subject__icontains=query) | Q(email__icontains=query) |
                                 Q(message__icontains=query))
    state = request.GET.get("ticket_state")
    if state in ("open", "resolved"):
        tickets = tickets.filter(resolved=state == "resolved")
    elif state in ("read", "unread"):
        tickets = tickets.filter(is_read=state == "read")
    return tickets.order_by("resolved", "-created_at", "pk")


@staff_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def account_detail(request, pk):
    require_permission(request, "accounts.view_user")
    queryset = User.objects.select_related("profile")
    if request.method == "POST":
        queryset = queryset.select_for_update(of=("self",))
    account = get_object_or_404(queryset, pk=pk)
    can_edit = not account.is_staff and not account.is_superuser and request.user.has_perm("accounts.change_user")
    can_delete = can_edit and request.user.is_superuser and not account.children.exists()
    form = AccountNameForm(initial={"full_name":getattr(getattr(account, "profile", None), "full_name", "")})
    if request.method == "POST":
        if not can_edit:
            raise PermissionDenied
        form = AccountNameForm(request.POST)
        if form.is_valid():
            profile, _ = Profile.objects.get_or_create(
                user=account, defaults={"consent_at":timezone.now()},
            )
            profile.full_name = form.cleaned_data["full_name"]
            profile.save(update_fields=["full_name", "updated_at"])
            AuditLog.objects.create(actor=request.user, action=f"Updated display name for account {pk}")
            messages.success(request, "Account details saved.")
            return redirect("admin-account-detail", pk=pk)
    return render(request, "administration/account.html", {
        "account":account, "form":form, "can_edit":can_edit, "can_delete":can_delete,
    })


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
@require_POST
@transaction.atomic
def ticket_action(request, pk):
    action = request.POST.get("action")
    require_permission(request, "administration.delete_supportticket" if action == "delete" else
                       "administration.change_supportticket")
    ticket = get_object_or_404(SupportTicket.objects.select_for_update(), pk=pk)
    if action == "delete":
        if request.POST.get("confirm") != "1":
            messages.error(request, "Confirm the deletion before continuing.")
            return redirect("admin-support")
        ticket.delete()
    elif action in ("read", "unread"):
        ticket.is_read = action == "read"
        ticket.save(update_fields=["is_read", "updated_at"])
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
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="enquiries.csv"'
    writer = csv.writer(response)
    writer.writerow(["Received", "Email", "Subject", "Message", "Resolved", "Read"])
    for ticket in ticket_query(request).iterator():
        writer.writerow(map(safe_cell, [ticket.created_at.isoformat(), ticket.email, ticket.subject,
                                        ticket.message, ticket.resolved, ticket.is_read]))
    AuditLog.objects.create(actor=request.user, action="Exported support enquiries")
    return response
