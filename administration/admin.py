from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import Group

from accounts.models import User
from administration.models import (
    Announcement,
    AuditLog,
    DailyVisit,
    DatabaseBackup,
    EmailLog,
    EmailTemplate,
    JobRun,
    SiteContent,
    SiteSettings,
    SupportTicket,
    TicketReply,
)

admin.site.site_header = "Medicine-Timing Administration"
admin.site.site_title = "Medicine-Timing Admin"
admin.site.index_title = "Service operations"
admin.site.index_template = "admin/operations_index.html"


class AuditedAdmin(admin.ModelAdmin):
    def get_queryset(self, request):
        if self.has_view_or_change_permission(request):
            AuditLog.objects.create(actor=request.user, action=f"Viewed {self.model._meta.label}")
        return super().get_queryset(request)

    def log_addition(self, request, obj, message):
        AuditLog.objects.create(actor=request.user, action=f"Added {self.model._meta.label} {obj.pk}")
        return super().log_addition(request, obj, message)

    def log_deletions(self, request, queryset):
        for obj in queryset:
            AuditLog.objects.create(actor=request.user, action=f"Deleted {self.model._meta.label} {obj.pk}")
        return super().log_deletions(request, queryset)

    def log_change(self, request, obj, message):
        AuditLog.objects.create(actor=request.user, action=f"Changed {self.model._meta.label} {obj.pk}")
        return super().log_change(request, obj, message)


class StaffCreationForm(UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "is_staff", "groups")


@admin.register(User)
class AccountAdmin(AuditedAdmin):
    list_display = ("username", "is_active", "is_staff", "date_joined")
    fields = ("username", "email", "is_active", "last_login", "date_joined")
    readonly_fields = ("username", "email", "last_login", "date_joined")
    actions = None

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("username", "email", "password1", "password2", "is_staff", "groups")
        if request.user.is_superuser:
            return (*self.fields, "is_staff", "groups", "user_permissions")
        return self.fields

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        if obj.pk == request.user.pk:
            return (*self.readonly_fields, "is_active", "is_staff", "groups", "user_permissions")
        return self.readonly_fields

    def get_form(self, request, obj=None, **kwargs):
        if obj is None:
            kwargs["form"] = StaffCreationForm
        return super().get_form(request, obj, **kwargs)

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(SupportTicket)
class TicketAdmin(AuditedAdmin):
    list_display = ("subject", "email", "category", "status", "resolved", "created_at")
    list_filter = ("status", "category", "resolved")


@admin.register(Announcement)
class AnnouncementAdmin(AuditedAdmin):
    list_display = ("title", "published", "created_at")


class ReadOnlyAdmin(AuditedAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(JobRun)
class JobAdmin(ReadOnlyAdmin):
    list_display = ("job", "last_success", "failures", "last_error")


@admin.register(AuditLog)
class AuditAdmin(ReadOnlyAdmin):
    list_display = ("action", "actor", "created_at")

    def get_queryset(self, request):
        return admin.ModelAdmin.get_queryset(self, request)


@admin.register(SiteContent)
class SiteContentAdmin(AuditedAdmin):
    list_display = ("title", "kind", "published", "position")
    list_filter = ("kind", "published")
    search_fields = ("title", "body")


admin.site.unregister(Group)


@admin.register(Group)
class StaffGroupAdmin(AuditedAdmin, GroupAdmin):
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    has_add_permission = has_view_permission
    has_change_permission = has_view_permission
    has_delete_permission = has_view_permission


@admin.register(SiteSettings)
class SiteSettingsAdmin(AuditedAdmin):
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser and not SiteSettings.objects.exists()

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    has_change_permission = has_view_permission

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(DatabaseBackup)
class DatabaseBackupAdmin(ReadOnlyAdmin):
    list_display = ("filename", "engine", "size_bytes", "status", "created_by", "created_at")

    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(TicketReply)
class TicketReplyAdmin(ReadOnlyAdmin):
    list_display = ("ticket", "author", "emailed", "created_at")


@admin.register(EmailTemplate)
class EmailTemplateAdmin(AuditedAdmin):
    list_display = ("name", "slug", "subject", "is_active")


@admin.register(EmailLog)
class EmailLogAdmin(ReadOnlyAdmin):
    list_display = ("recipient", "subject", "status", "created_at")


@admin.register(DailyVisit)
class DailyVisitAdmin(ReadOnlyAdmin):
    list_display = ("day", "views", "unique_visitors")
