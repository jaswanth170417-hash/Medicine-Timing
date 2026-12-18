from django.apps import AppConfig


class AdministrationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "administration"

    def ready(self):
        from django.contrib.auth.signals import user_logged_out
        user_logged_out.connect(_log_staff_logout, dispatch_uid="administration.log_staff_logout")


def _log_staff_logout(sender, request, user, **kwargs):
    if user and getattr(user, "is_staff", False):
        from administration.models import AuditLog
        AuditLog.objects.create(actor=user, action="Signed out of Medicine-Timing administration")
