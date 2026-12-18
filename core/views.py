from django import forms
from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import redirect, render
from django.urls import reverse
from core.security import client_ip
from administration.models import SupportTicket

class ContactForm(forms.ModelForm):
    class Meta:
        model = SupportTicket
        fields = ["email", "subject", "message"]


def home(request, page=None):
    form = ContactForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        key = "support:" + client_ip(request)
        cache.add(key, 0, 900)
        if cache.incr(key) > 5:
            return error(request, 429, "Too many requests. Try again shortly.")
        ticket = form.save(commit=False)
        ticket.category = SupportTicket.Category.CONTACT
        ticket.status = SupportTicket.Status.OPEN
        ticket.save()
        messages.success(request, "Your message was sent to support.")
        return redirect(reverse("home") + "#contact")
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
    return error(request,500,"Something went wrong. Try again shortly.")
