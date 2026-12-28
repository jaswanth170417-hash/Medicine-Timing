from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.core.paginator import Paginator
from django.shortcuts import get_object_or_404, redirect, render

from inventory.models import Inventory, Refill
from reminders.services import low_stock

class StockForm(forms.Form):
    remaining = forms.IntegerField(min_value=0, max_value=1_000_000, label="Available quantity")
    threshold = forms.IntegerField(min_value=0, max_value=1_000_000)
    reason = forms.ChoiceField(choices=[("refill","Refill"),("correction","Correction")])

@login_required
def listing(request):
    items = Inventory.objects.filter(medicine__user=request.user).select_related("medicine").order_by("medicine__name","pk")
    return render(request, "inventory/list.html", {"items": Paginator(items, 20).get_page(request.GET.get("page"))})

@login_required
@transaction.atomic
def edit(request, pk):
    item = get_object_or_404(Inventory.objects.select_for_update().select_related("medicine"), medicine__user=request.user, pk=pk)
    form = StockForm(request.POST or None, initial={"remaining":item.remaining,"threshold":item.threshold})
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        log = Refill.objects.create(inventory=item, change=data["remaining"]-item.remaining,
                                    balance=data["remaining"], reason=data["reason"])
        item.remaining = data["remaining"]
        item.threshold = data["threshold"]
        item.save()
        low_stock(item, f"refill:{log.pk}")
        messages.success(request, "Inventory updated.")
        return redirect("inventory-edit", pk=pk)
    return render(request, "inventory/edit.html", {"item":item,"form":form,"history":item.history.all()})
