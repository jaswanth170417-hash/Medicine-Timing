from django.apps import AppConfig


class AdministrationConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "administration"

    def ready(self):
        from django.contrib.auth.signals import user_logged_out
        from django.db.models.signals import post_delete, post_save
        from administration.models import SiteContent, SiteSettings

        user_logged_out.connect(_log_staff_logout, dispatch_uid="administration.log_staff_logout")
        for model, fn in (
            (SiteSettings, _invalidate_settings),
            (SiteContent, _invalidate_content),
        ):
            post_save.connect(fn, sender=model, dispatch_uid=f"administration.invalidate.{model.__name__}.save")
            post_delete.connect(fn, sender=model, dispatch_uid=f"administration.invalidate.{model.__name__}.delete")


def _invalidate_settings(sender, **kwargs):
    from django.core.cache import cache
    from administration.content import SITE_SETTINGS_CACHE_KEY

    cache.delete(SITE_SETTINGS_CACHE_KEY)


def _invalidate_content(sender, **kwargs):
    from django.core.cache import cache
    from administration.content import SITE_CONTENT_CACHE_KEY

    cache.delete(SITE_CONTENT_CACHE_KEY)


def _log_staff_logout(sender, request, user, **kwargs):
    if user and getattr(user, "is_staff", False):
        from administration.models import AuditLog
        AuditLog.objects.create(actor=user, action="Signed out of Medicine-Timing administration")
