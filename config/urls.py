from django.contrib import admin
from django.contrib.auth import views as auth
from django.urls import path, reverse_lazy
from accounts import family, views as accounts
from accounts.forms import AccountPasswordResetForm
from appointments import views as appointments
from calendar_module.views import index as calendar
from core import views as core
from administration import views as administration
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
    path("",core.home,name="home"),
    path("privacy/",TemplateView.as_view(template_name="public/privacy.html"),name="privacy"),
    path("terms/",TemplateView.as_view(template_name="public/terms.html"),name="terms"),
    path("login/",accounts.sign_in,name="login"),
    path("parent/sign-in/",accounts.sign_in,{"portal": "parent"},name="parent-login"),
    path("child/sign-in/",accounts.sign_in,{"portal": "child"},name="child-login"),
    path("admin/sign-in/",accounts.sign_in,{"portal": "admin"},name="admin-login"),
    path("parent/register/",accounts.register,{"parent": True},name="parent-register"),
    path("family/",family.index,name="family"),
    path("family/enable/",family.enable,name="family-enable"),
    path("family/children/add/",family.create_child,name="child-create"),
    path("family/children/<uuid:pk>/password/",family.reset_child_password,name="child-password"),
    path("register/",accounts.register,name="register"),
    path("logout/",auth.LogoutView.as_view(),name="logout"),
    path("password/reset/",auth_form(auth.PasswordResetView,"Reset password","password_reset_done",
         form_class=AccountPasswordResetForm, email_template_name="accounts/reset_email.txt",subject_template_name="accounts/reset_subject.txt"),name="password_reset"),
    path("password/reset/sent/",auth.PasswordResetDoneView.as_view(template_name="accounts/reset_sent.html"),name="password_reset_done"),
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
    path("notifications/subscribe/",notifications.subscribe,name="push-subscribe"),
    path("service-worker.js",notifications.service_worker,name="service-worker"),
    path("admin/",RedirectView.as_view(pattern_name="admin-dashboard"),name="admin-entry"),
    path("admin-dashboard/",administration.dashboard,name="admin-dashboard"),
    path("admin-dashboard/accounts/<uuid:pk>/",administration.account_status,name="admin-account-status"),
    path("admin-dashboard/tickets/<uuid:pk>/",administration.ticket_status,name="admin-ticket-status"),
    path("admin-dashboard/announcements/add/",administration.announcement_create,name="admin-announcement-create"),
    path("admin-dashboard/announcements/<uuid:pk>/publish/",administration.announcement_publish,name="admin-announcement-publish"),
    path("django-admin/operations/",admin.site.admin_view(administration.operations),name="admin-operations"),
    path("django-admin/",admin.site.urls),
]
