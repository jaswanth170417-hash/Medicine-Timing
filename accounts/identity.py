import re
import secrets
import smtplib

import requests
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.core.cache import cache
from django.core.mail import send_mail
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.urls import path
from django.utils.crypto import salted_hmac, constant_time_compare
from django.views.decorators.http import require_POST
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2.id_token import verify_oauth2_token

from core.email_backend import BrevoEmailBackend, brevo_enabled
from core.security import client_ip, over_limit
from accounts.models import User, VerifiedContact


def options(request):
    return {"google_id":settings.GOOGLE_CLIENT_ID,
            "signup_browser_required": settings.SIGNUP_BOT_PROTECTION,
            "sms_enabled":all((settings.TWILIO_VERIFY_SID,settings.TWILIO_ACCOUNT_SID,settings.TWILIO_AUTH_TOKEN))}


def limited(request, key, limit):
    id_hit = over_limit("verify-id", key, limit, 600)
    ip_hit = over_limit("verify-ip", client_ip(request), limit, 600)
    return id_hit or ip_hit


def sms(number, code=None):
    endpoint = "VerificationCheck" if code else "Verifications"
    response = requests.post(
        f"https://verify.twilio.com/v2/Services/{settings.TWILIO_VERIFY_SID}/{endpoint}",
        data={"To":number, **({"Code":code} if code else {"Channel":"sms"})},
        auth=(settings.TWILIO_ACCOUNT_SID,settings.TWILIO_AUTH_TOKEN),timeout=8)
    response.raise_for_status()
    return response.json()["status"] == ("approved" if code else "pending")


def member(request,user):
    if user and user.is_active and not user.is_staff and user.role != User.Role.CHILD:
        login(request,user,backend="accounts.backends.CareBackend")
        request.session.set_expiry(0)
        return redirect("dashboard")
    messages.error(request,"Use your password and verify your contact details in My Profile.")
    return redirect("login")


@require_POST
def google(request):
    if request.user.is_authenticated or not settings.GOOGLE_CLIENT_ID or limited(request,"google:"+client_ip(request),12):
        return redirect("login")
    try:
        claims = verify_oauth2_token(request.POST.get("credential",""),Request(),settings.GOOGLE_CLIENT_ID)
        if claims.get("email_verified") is True and claims.get("email"):
            email = claims["email"].lower()
            return member(request,User.objects.filter(email=email,verified__email=email).first())
    except (GoogleAuthError,ValueError,requests.RequestException):
        pass
    return member(request,None)


def verify(request,kind):
    signed = request.user.is_authenticated
    back = "profile" if signed else "login"
    if kind == "email" and not signed or kind == "mobile" and not options(request)["sms_enabled"]:
        return redirect(back)
    if signed and request.user.role == User.Role.CHILD:
        return redirect(back)
    pending = request.session.get("challenge",{})
    if request.method == "POST":
        code = request.POST.get("code","").strip()
        value = (request.user.email if kind=="email" else request.user.profile.mobile) if signed else request.POST.get("mobile","")
        if kind=="mobile":
            value = re.sub(r"[ ()-]","",value)
        if code:
            if not re.fullmatch(r"[0-9]{4,10}", code):
                messages.error(request, "Enter the numeric verification code.")
                return redirect(request.path + "?check=1")
            value = pending.get("value","")
        if not value or (kind=="mobile" and not re.fullmatch(r"\+[1-9][0-9]{7,14}",value)):
            messages.error(request,"Use a mobile number with country code, starting with +.")
            return redirect(back)
        if limited(request,kind+value,10):
            messages.error(request,"Too many attempts. Try again in ten minutes.")
            return redirect(back)
        try:
            if not code:
                challenge = {"kind":kind,"value":value,"user":str(request.user.pk),"nonce":secrets.token_hex(16)}
                key = challenge["nonce"]
                if kind=="email":
                    pin = f"{secrets.randbelow(1000000):06d}"
                    send_mail("Verify your Medicine-Timing email",f"Your code is {pin}. It expires in ten minutes.",
                              settings.DEFAULT_FROM_EMAIL,[value],
                              connection=BrevoEmailBackend() if brevo_enabled() else None)
                    cache.set(key,salted_hmac(key,pin).hexdigest(),600)
                elif signed or VerifiedContact.objects.filter(mobile=value).exists():
                    if sms(value):
                        cache.set(key,"sms",600)
                request.session["challenge"] = challenge
                return redirect(request.path+"?check=1")
            key = pending.get("nonce","")
            expected = cache.get(key) if key else None
            valid = (expected and pending["kind"]==kind and pending["user"]==str(request.user.pk)
                     and (sms(value,code) if kind=="mobile" else constant_time_compare(expected,salted_hmac(key,code).hexdigest())))
            if valid and cache.delete(key):
                request.session.pop("challenge",None)
                if not signed:
                    return member(request,User.objects.filter(verified__mobile=value).first())
                current = request.user.email if kind=="email" else re.sub(r"[ ()-]","",request.user.profile.mobile)
                if current==value:
                    VerifiedContact.objects.update_or_create(user=request.user,defaults={kind:value})
                    messages.success(request,"Contact verified.")
                    return redirect(back)
            elif key and expected and over_limit("otp-attempt", key, 4, 600):
                cache.delete(key)
                request.session.pop("challenge", None)
                messages.error(request, "Too many incorrect codes. Request a new code.")
                return redirect(back)
            messages.error(request,"Invalid or expired code.")
        except (OSError,smtplib.SMTPException,ValueError,IntegrityError,requests.RequestException):
            messages.error(request,"Verification unavailable. Check your details or try again later.")
            return redirect(back)
    return render(request,"accounts/verify.html",{"kind":kind,"check":request.GET.get("check") or request.POST.get("code")})


urlpatterns = [path("google/",google),path("email/",verify,{"kind":"email"}),
               path("mobile/",verify,{"kind":"mobile"})]
