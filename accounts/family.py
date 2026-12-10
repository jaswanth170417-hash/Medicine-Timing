import secrets

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.forms import ChildPasswordReset, ChildRegistration
from accounts.models import Preferences, Profile, User


def require_parent(user):
    if user.role != User.Role.PARENT or user.is_staff:
        raise PermissionDenied


@login_required(login_url="parent-login")
def index(request):
    require_parent(request.user)
    children = request.user.children.filter(role=User.Role.CHILD).select_related("profile").order_by("date_joined")
    return render(request, "accounts/family.html", {"children": children})


@login_required
@require_POST
def enable(request):
    user = request.user
    if user.is_staff or user.role != User.Role.MEMBER:
        raise PermissionDenied
    User.objects.filter(pk=user.pk, role=User.Role.MEMBER, is_staff=False).update(role=User.Role.PARENT)
    messages.success(request, "Family accounts are enabled.")
    return redirect("family")


@login_required(login_url="parent-login")
@transaction.atomic
def create_child(request):
    parent = User.objects.select_for_update().get(pk=request.user.pk)
    require_parent(parent)
    username = "child-" + secrets.token_hex(8)
    child = User(username=username, email=username + "@medicine-timing.invalid", role=User.Role.CHILD, parent=parent)
    form = ChildRegistration(child, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        child.first_name = form.cleaned_data["display_name"]
        form.save()
        Profile.objects.create(
            user=child, full_name=child.first_name, mobile="", consent_at=timezone.now(),
            timezone=getattr(getattr(parent, "profile", None), "timezone", "Asia/Kolkata"),
        )
        Preferences.objects.create(user=child)
        messages.success(request, "Child login created. Share the username and the password you chose privately.")
        return redirect("family")
    return render(request, "accounts/child_form.html", {"form": form, "title": "Create a child login", "creating": True})


@login_required(login_url="parent-login")
@transaction.atomic
def reset_child_password(request, pk):
    require_parent(request.user)
    child = get_object_or_404(
        User.objects.select_for_update(), pk=pk, parent=request.user, role=User.Role.CHILD, is_staff=False,
    )
    form = ChildPasswordReset(child, request.user, request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Child password updated. Existing sessions will need to sign in again.")
        return redirect("family")
    return render(request, "accounts/child_form.html", {"form": form, "title": "Reset child password"})
