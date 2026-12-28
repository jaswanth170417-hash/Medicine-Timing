"""One administrator verification policy for both administration interfaces."""
from django.conf import settings
from django.utils.crypto import salted_hmac

VERIFIED_SESSION = "_admin_mfa_user"
PENDING_SESSION = "_pending_admin_2fa"
CHALLENGE_TTL = 300


def admin_mfa_required(site_config):
    return settings.ADMIN_MFA_REQUIRED or bool(
        site_config and site_config.require_admin_2fa
    )


def admin_mfa_verified(request):
    return request.session.get(VERIFIED_SESSION) == str(request.user.pk)


def otp_digest(token, code):
    return salted_hmac("medicine-timing.admin-otp", f"{token}:{code}",
                       algorithm="sha256").hexdigest()
