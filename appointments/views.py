from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from appointments.models import Appointment, Doctor
from appointments.services import ACTIVE, update_alerts

INTERVALS = [(10080,"One week"),(1440,"One day"),(720,"Twelve hours"),(60,"One hour"),(30,"Thirty minutes")]

class DoctorForm(forms.ModelForm):
    class Meta:
        model = Doctor
        fields = ["name","specialization","clinic","address","phone"]
        labels = {"name":"Doctor name","phone":"Contact number"}

class AppointmentForm(forms.ModelForm):
    intervals = forms.TypedMultipleChoiceField(choices=INTERVALS, coerce=int, required=False, widget=forms.CheckboxSelectMultiple)
    custom = forms.IntegerField(min_value=1, max_value=525600, required=False, label="Custom reminder in minutes before visit")

    class Meta:
        model = Appointment
        fields = ["at","kind","reason","notes","intervals","custom"]
        widgets = {"at":forms.DateTimeInput(attrs={"type":"datetime-local"}, format="%Y-%m-%dT%H:%M")}

@login_required
def listing(request):
    items = Appointment.objects.filter(user=request.user).select_related("doctor").order_by("-at","pk")
    return render(request, "appointments/list.html", {"items": Paginator(items, 20).get_page(request.GET.get("page"))})

@login_required
def detail(request, pk):
    item = get_object_or_404(Appointment.objects.select_related("doctor"), user=request.user, pk=pk)
    return render(request, "appointments/detail.html", {"item":item, "alerts":item.alerts.order_by("due")})

@login_required
@transaction.atomic
def edit(request, pk=None):
    item = get_object_or_404(Appointment.objects.select_for_update(), user=request.user, pk=pk) if pk else Appointment(user=request.user)
    doctor = item.doctor if pk else Doctor(user=request.user)
    old_time = item.at
    offsets = set(item.reminder_offsets) if pk else {1440,60}
    standard = {value for value, _ in INTERVALS}
    form = AppointmentForm(request.POST or None, instance=item, prefix="visit",
                           initial={"intervals":list(offsets & standard), "custom":next(iter(offsets-standard), None)})
    doctor_form = DoctorForm(request.POST or None, instance=doctor, prefix="doctor")
    if request.method == "POST" and all([form.is_valid(), doctor_form.is_valid()]):
        if item.at != old_time and item.at <= timezone.now():
            form.add_error("at", "Choose a future appointment date and time.")
        else:
            item.doctor = doctor_form.save()
            if pk and item.at != old_time:
                item.status = Appointment.Status.RESCHEDULED
            offsets = form.cleaned_data["intervals"] + ([form.cleaned_data["custom"]] if form.cleaned_data["custom"] else [])
            item.reminder_offsets = sorted(set(offsets))
            form.save()
            update_alerts(item, offsets, timezone.now())
            messages.success(request, "Appointment saved.")
            return redirect("appointment-detail", pk=item.pk)
    return render(request, "components/form.html", {"form":form,"extra_form":doctor_form,
                                                    "title":"Edit or reschedule appointment" if pk else "Add appointment"})

@login_required
@require_POST
@transaction.atomic
def change(request, pk):
    item = get_object_or_404(Appointment.objects.select_for_update(), user=request.user, pk=pk)
    action = request.POST.get("status")
    if action not in [Appointment.Status.COMPLETED, Appointment.Status.CANCELLED, Appointment.Status.MISSED]:
        raise Http404
    if item.status in ACTIVE or item.status == Appointment.Status.MISSED:
        item.status = action
        item.save(update_fields=["status","updated_at"])
        update_alerts(item, [], timezone.now())
    return redirect("appointment-detail", pk=pk)
