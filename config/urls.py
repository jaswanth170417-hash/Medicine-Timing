from django.contrib import admin
from django.contrib.auth import views as auth
from django.templatetags.static import static
from django.utils.functional import lazy
from django.urls import include, path, reverse_lazy
from accounts import views as accounts
from accounts.forms import AccountPasswordResetForm
from appointments import views as appointments
from calendar_module.views import index as calendar
from core import views as core
from core import health
from core.email_backend import reset_sender_is_test_only
from administration import views as administration
from administration import management_views, reports as admin_reports
from django.views.generic import RedirectView, TemplateView
from dashboard.views import index as dashboard
from inventory import views as inventory
from medicines import views as medicines
from notifications import views as notifications
from reminders import views as reminders
from reports import views as reports

handler400 = core.bad_request
handler403 = core.forbidden
handler404 = core.not_found
handler500 = core.unavailable

def auth_form(view,title,success,**kwargs):
    return view.as_view(template_name="components/form.html",extra_context={"title":title},
                        success_url=reverse_lazy(success),**kwargs)

urlpatterns = [
    path("health/ready/", health.ready, name="health-ready"),
    path("health/reminders/", health.reminders_ready, name="health-reminders"),
    path("i18n/", include("django.conf.urls.i18n")),
    path("favicon.ico", RedirectView.as_view(url=lazy(static, str)("images/medicine-timing.ico"))),
    path("api/v1/", include("core.api")),
    path("identity/", include("accounts.identity")),
    *[path(page + "/", core.home, {"page":page}, name=page)
      for page in ("features","about","how-it-works","faq","contact")],
    path("download/android/preview/", core.android_preview, name="android-preview"),
    path("download/android/", core.android_download, name="android-download"),
    path("",core.home,name="home"),
    path("privacy/",TemplateView.as_view(template_name="public/privacy.html"),name="privacy"),
    path("terms/",TemplateView.as_view(template_name="public/terms.html"),name="terms"),
    path("robots.txt", core.robots_txt, name="robots-txt"),
    path("googlee60c54774c664e44.html", core.google_site_verification, name="google-site-verification"),
    path("sitemap.xml", core.sitemap_xml, name="sitemap-xml"),
    path("login/",accounts.sign_in,name="login"),
    path("admin/sign-in/",accounts.sign_in,{"portal": "admin"},name="admin-login"),
    path("admin/verify-2fa/",accounts.admin_verify_2fa,name="admin-verify-2fa"),
    path("register/",accounts.register,name="register"),
    path("logout/",auth.LogoutView.as_view(),name="logout"),
    path("password/reset/",auth_form(auth.PasswordResetView,"Reset password","password_reset_done",
         form_class=AccountPasswordResetForm, email_template_name="accounts/reset_email.txt",subject_template_name="accounts/reset_subject.txt"),name="password_reset"),
    path("password/reset/sent/", auth.PasswordResetDoneView.as_view(
        template_name="accounts/reset_sent.html", extra_context={"test_sender": reset_sender_is_test_only},
    ), name="password_reset_done"),
    path("password/reset/<uidb64>/<token>/",auth_form(auth.PasswordResetConfirmView,"Choose a new password","login"),name="password_reset_confirm"),
    path("password/change/",auth_form(auth.PasswordChangeView,"Change password","profile"),name="password_change"),
    path("profile/",accounts.profile,name="profile"),
    path("profile/photo/",accounts.photo,name="profile-photo"),
    path("profile/export/",accounts.export,name="personal-export"),
    path("profile/delete/",accounts.delete,name="account-delete"),
    path("dashboard/",dashboard,name="dashboard"),
    path("medicines/",medicines.listing,name="medicines"),
    path("medicines/add/",medicines.edit,name="medicine-add"),
    path("medicines/<uuid:pk>/",medicines.detail,name="medicine-detail"),
    path("medicines/<uuid:pk>/edit/",medicines.edit,name="medicine-edit"),
    path("medicines/<uuid:pk>/change/",medicines.change,name="medicine-change"),
    path("medicines/<uuid:pk>/photo/",medicines.photo,name="medicine-photo"),
    path("reminders/",reminders.listing,name="reminders"),
    path("reminders/<uuid:pk>/",reminders.detail,name="reminder-detail"),
    path("appointments/",appointments.listing,name="appointments"),
    path("appointments/add/",appointments.edit,name="appointment-add"),
    path("appointments/<uuid:pk>/",appointments.detail,name="appointment-detail"),
    path("appointments/<uuid:pk>/edit/",appointments.edit,name="appointment-edit"),
    path("appointments/<uuid:pk>/change/",appointments.change,name="appointment-change"),
    path("calendar/",calendar,name="calendar"),
    path("inventory/",inventory.listing,name="inventory"),
    path("inventory/<uuid:pk>/",inventory.edit,name="inventory-edit"),
    path("reports/uploads/<uuid:pk>/",reports.uploaded_download,name="uploaded-report-download"),
    path("reports/uploads/<uuid:pk>/delete/",reports.uploaded_delete,name="uploaded-report-delete"),
    path("reports/",reports.index,name="reports"),
    path("reports/<uuid:pk>/",reports.download,name="report-download"),
    path("notifications/",notifications.listing,name="notifications"),
    path("notifications/change/",notifications.change,name="notification-change"),
    path("notifications/send-message/",notifications.send_message_view,name="send-message"),
    path("notifications/subscribe/",notifications.subscribe,name="push-subscribe"),
    path("webhooks/messaging/twilio/",notifications.twilio_webhook,name="twilio-webhook"),
    path("webhooks/messaging/meta/",notifications.meta_webhook,name="meta-webhook"),
    path("service-worker.js",notifications.service_worker,name="service-worker"),
    path("admin/",RedirectView.as_view(pattern_name="admin-dashboard"),name="admin-entry"),
    path("admin-dashboard/",administration.dashboard,name="admin-dashboard"),
    *[path(f"admin-dashboard/{section}/", administration.dashboard, {"section": section},
           name=f"admin-{section}") for section in administration.SECTION_PAGES],
    path("admin-dashboard/accounts/add/", management_views.account_create, name="admin-account-create"),
    path("admin-dashboard/accounts/<uuid:pk>/details/", management_views.account_detail, name="admin-account-detail"),
    path("admin-dashboard/accounts/<uuid:pk>/delete/", management_views.account_delete, name="admin-account-delete"),
    path("admin-dashboard/support/export/", management_views.ticket_export, name="admin-ticket-export"),
    path("admin-dashboard/support/<uuid:pk>/", management_views.ticket_detail, name="admin-ticket-detail"),
    path("admin-dashboard/support/<uuid:pk>/action/", management_views.ticket_action, name="admin-ticket-action"),
    path("admin-dashboard/analytics/", admin_reports.analytics, name="admin-analytics"),
    path("admin-dashboard/audit/export/", administration.audit_export, name="admin-audit-export"),
    path("admin-dashboard/sessions/revoke/", administration.session_revoke, name="admin-session-revoke"),
    path("admin-dashboard/monitoring/", administration.system_monitoring, name="admin-monitoring"),
    path("admin-dashboard/emails/", management_views.email_management, name="admin-emails"),
    path("admin-dashboard/emails/templates/<uuid:pk>/", management_views.email_template_edit, name="admin-email-template-edit"),
    path("admin-dashboard/database/", admin_reports.database_status, name="admin-database"),
    path("admin-dashboard/database/records/export/", admin_reports.database_records_export, name="admin-database-records-export"),
    path("admin-dashboard/database/backup/", admin_reports.database_backup_create, name="admin-database-backup"),
    path("admin-dashboard/database/backups/<uuid:pk>/download/", admin_reports.database_backup_download, name="admin-database-backup-download"),
    path("admin-dashboard/database/export/", admin_reports.database_export, name="admin-database-export"),
    path("admin-dashboard/database/restore/", admin_reports.database_restore, name="admin-database-restore"),
    path("site-media/image/<uuid:pk>/", management_views.site_media_image, name="site-media-image"),
    path("site-media/document/<uuid:pk>/", management_views.site_media_document, name="site-media-document"),
    path("admin-dashboard/content/", management_views.content_list, name="admin-content"),
    path("admin-dashboard/content/<uuid:pk>/edit/", management_views.content_edit, name="admin-content-edit"),
    path("admin-dashboard/content/<uuid:pk>/toggle/", management_views.content_toggle, name="admin-content-toggle"),
    path("admin-dashboard/content/<uuid:pk>/delete/", management_views.content_delete, name="admin-content-delete"),
    path("admin-dashboard/settings/", management_views.website_settings_view, name="admin-settings"),
    path("admin-dashboard/staff/", management_views.staff_management, name="admin-staff"),
    path("admin-dashboard/staff/<uuid:pk>/edit/", management_views.staff_edit, name="admin-staff-edit"),
    path("admin-dashboard/roles/<int:pk>/edit/", management_views.role_edit, name="admin-role-edit"),
    path("admin-dashboard/accounts/<uuid:pk>/",administration.account_status,name="admin-account-status"),
    path("admin-dashboard/tickets/<uuid:pk>/",administration.ticket_status,name="admin-ticket-status"),
    path("admin-dashboard/announcements/add/",administration.announcement_create,name="admin-announcement-create"),
    path("admin-dashboard/announcements/<uuid:pk>/publish/",administration.announcement_publish,name="admin-announcement-publish"),
    # Django admin's password-only view must never be an independent login path.
    path("django-admin/login/",accounts.sign_in,{"portal": "admin"},name="django-admin-login"),
    path("django-admin/operations/",admin.site.admin_view(administration.operations),name="admin-operations"),
    path("django-admin/",admin.site.urls),
]
