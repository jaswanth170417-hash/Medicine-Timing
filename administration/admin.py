from django.contrib import admin
from accounts.models import User
from administration.models import Announcement, AuditLog, JobRun, SupportTicket

admin.site.site_header = "Medicine Timing Administration"
admin.site.site_title = "Medicine Timing Admin"
admin.site.index_title = "Service operations"
admin.site.index_template = "admin/operations_index.html"

class AuditedAdmin(admin.ModelAdmin):
    def get_queryset(self, request):
        if self.has_view_or_change_permission(request):
            AuditLog.objects.create(actor=request.user, action=f"Viewed {self.model._meta.label}")
        return super().get_queryset(request)

    def log_change(self, request, obj, message):
        AuditLog.objects.create(actor=request.user, action=f"Changed {self.model._meta.label}")
        return super().log_change(request, obj, message)

@admin.register(User)
class AccountAdmin(AuditedAdmin):
    list_display = ("username","is_active","is_staff","date_joined")
    fields = ("username","email","is_active","last_login","date_joined")
    readonly_fields = ("username","email","last_login","date_joined")
    actions = None
    def has_add_permission(self, request):
        return False
    def has_delete_permission(self, request, obj=None):
        return False
    def has_change_permission(self, request, obj=None):
        return (not obj or not obj.is_staff or request.user.is_superuser) and super().has_change_permission(request,obj)

@admin.register(SupportTicket)
class TicketAdmin(AuditedAdmin):
    list_display = ("subject","email","resolved","created_at")
    list_filter = ("resolved",)

@admin.register(Announcement)
class AnnouncementAdmin(AuditedAdmin):
    list_display = ("title","published","created_at")

class ReadOnlyAdmin(AuditedAdmin):
    def has_add_permission(self, request):
        return False
    def has_change_permission(self, request, obj=None):
        return False
    def has_delete_permission(self, request, obj=None):
        return False

@admin.register(JobRun)
class JobAdmin(ReadOnlyAdmin):
    list_display = ("job","last_success","failures","last_error")

@admin.register(AuditLog)
class AuditAdmin(ReadOnlyAdmin):
    list_display = ("action","actor","created_at")
    def get_queryset(self, request):
        return admin.ModelAdmin.get_queryset(self,request)
