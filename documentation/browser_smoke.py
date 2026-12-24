"""Run with Playwright and Chrome installed. Uses a temporary in-memory database only."""
import os
import sys
from pathlib import Path
from threading import Thread
from contextlib import ExitStack
from wsgiref.simple_server import make_server

os.environ.update(PYTHON_DOTENV_DISABLED="1", DJANGO_SETTINGS_MODULE="config.settings",
                  DJANGO_DEBUG="1", DJANGO_ALLOWED_HOSTS="127.0.0.1",
                  DATABASE_URL="sqlite:///:memory:")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import django
from django.conf import settings
settings.DATABASES["default"]["NAME"] = "file:medtime-browser?mode=memory&cache=shared"
django.setup()
from django.contrib.staticfiles.handlers import StaticFilesHandler
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from django.db import connection
from django.urls import reverse
from django.utils import timezone
from medicines.models import Medicine
from reminders.models import Reminder
from inventory.models import Inventory
from appointments.models import Appointment, Doctor
from playwright.sync_api import sync_playwright
from accounts.models import User
from notifications.models import Notification


def check():
    assert connection.vendor == "sqlite" and "mode=memory" in connection.settings_dict["NAME"]
    call_command("migrate", verbosity=0, interactive=False)
    import secrets
    password = secrets.token_urlsafe(24)
    user = User.objects.create_user("browser@example.test", "browser@example.test", password)
    Notification.objects.create(user=user, key="sample", title="Browser check", body="Sample")
    admin = User.objects.create_superuser("admin-browser@example.test", "admin-browser@example.test", password)
    now = timezone.now()
    medicine = Medicine.objects.create(user=user, name="Example prescription", dosage="As prescribed",
                                       category="Tablet", frequency="Daily", start=now.date())
    stock = Inventory.objects.create(medicine=medicine, initial=30, remaining=24)
    reminder = Reminder.objects.create(medicine=medicine, scheduled=now, due=now)
    doctor = Doctor.objects.create(user=user, name="Example clinician")
    appointment = Appointment.objects.create(user=user, doctor=doctor, at=now, kind="general")
    widths = (320, 375, 390, 430, 768, 1024, 1280, 1440, 1920)
    public = ("/", "/features/", "/about/", "/how-it-works/", "/faq/", "/contact/",
              "/privacy/", "/terms/", "/login/", "/admin/sign-in/", "/register/",
              "/password/reset/", "/password/reset/sent/")
    with make_server("127.0.0.1", 0, StaticFilesHandler(get_wsgi_application())) as server, ExitStack() as cleanup, sync_playwright() as pw:
        Thread(target=server.serve_forever, daemon=True).start()
        cleanup.callback(server.shutdown)
        browser = pw.chromium.launch(channel="chrome", headless=True)
        base = f"http://127.0.0.1:{server.server_port}"
        page = browser.new_page(viewport={"width":375,"height":812})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on("console", lambda msg: errors.append(msg.text) if "Content Security Policy" in msg.text else None)
        page.set_default_timeout(7000)

        def visit(path):
            response = page.goto(base + path)
            assert response.status == 200, (path, response.status)
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), (
                path, page.viewport_size,
                page.evaluate("""Array.from(document.querySelectorAll('body *'))
                    .filter(e => e.getBoundingClientRect().right > innerWidth + 1 &&
                        !e.closest('.table-scroll'))
                    .slice(0, 12).map(e => [e.tagName, e.className, Math.round(e.getBoundingClientRect().right)])"""),
            )

        for width in widths:
            page.set_viewport_size({"width": width, "height": 850})
            for path in public:
                visit(path)
            visit("/")
            public_menu = page.locator(".public-mobile-nav > summary")
            nav = page.get_by_role("navigation", name="Main navigation")
            if width <= 960:
                assert public_menu.is_visible()
                assert not nav.is_visible()
                public_menu.click()
                assert nav.is_visible()
                page.keyboard.press("Escape")
                assert not nav.is_visible()
                assert public_menu.evaluate("(button) => button === document.activeElement")
                public_menu.click()
                nav.get_by_role("link", name="Contact", exact=True).click()
                assert page.url == base + "/#contact"
                assert not nav.is_visible()
                assert page.locator("#contact").evaluate("(section) => section === document.activeElement")
            else:
                assert not public_menu.is_visible()
                assert nav.is_visible()
        visit("/features/?tracking=example")
        assert page.locator("link[rel=canonical]").get_attribute("href") == base + "/features/"
        assert page.locator("meta[property='og:image']").get_attribute("content") == base + "/static/images/social-preview.png"
        assert page.request.get(base + "/static/images/social-preview.png").ok
        visit("/login/")
        assert page.locator('a[href="/admin/sign-in/"]').count() == 0
        page.wait_for_function("document.querySelector('.field-with-icon use').getBBox().width > 0")
        toggle = page.locator("[data-password-toggle]")
        toggle.click()
        assert page.locator("#password").get_attribute("type") == "text"
        toggle.click()
        assert page.locator("#password").get_attribute("type") == "password"
        page.fill("#email", user.email)
        page.fill("#password", password)
        page.click(".sign-in-submit")
        page.wait_for_url("**/dashboard/")
        page.wait_for_function("document.querySelector('[data-month-summary]').textContent.includes('taken')")
        visit("/medicines/add/")
        times = page.locator(".dose-time-row input")
        times.first.fill("08:15")
        page.get_by_role("button", name="+ Add time").click()
        times.last.fill("19:45")
        assert page.locator("#id_times").input_value() == "08:15"
        assert page.locator("input[name=times]").input_value() == "08:15, 19:45"
        details = (
            reverse("medicine-detail", args=[medicine.pk]), reverse("medicine-edit", args=[medicine.pk]),
            reverse("appointment-detail", args=[appointment.pk]), reverse("appointment-edit", args=[appointment.pk]),
            reverse("reminder-detail", args=[reminder.pk]), reverse("inventory-edit", args=[stock.pk]),
        )
        for width in widths:
            page.set_viewport_size({"width":width,"height":850})
            for path in ("/dashboard/","/medicines/","/medicines/add/","/reminders/","/profile/","/appointments/",
                         "/calendar/","/inventory/","/reports/","/notifications/","/appointments/add/",
                         "/password/change/", *details):
                visit(path)
        page.set_viewport_size({"width":375,"height":812})
        visit("/notifications/")
        page.locator("#menu-toggle").click()
        assert page.locator("#menu-toggle").get_attribute("aria-expanded") == "true"
        page.keyboard.press("Escape")
        assert page.locator("#menu-toggle").get_attribute("aria-expanded") == "false"
        button = page.locator("#read-all button")
        badge = page.locator("[data-unread]")
        page.route("**/notifications/change/", lambda route: route.abort())
        button.click()
        page.get_by_text("Could not confirm", exact=False).wait_for()
        assert badge.count() and all(b.is_visible() for b in badge.all()) and button.is_enabled()
        page.unroute("**/notifications/change/")
        button.click()
        page.get_by_text("All notifications marked as read.").wait_for()
        assert not any(b.is_visible() for b in badge.all())
        visit("/notifications/")
        assert badge.count() == 0
        assert page.locator("meta[name=robots]").get_attribute("content") == "noindex, nofollow"
        page.context.clear_cookies()
        visit("/admin/sign-in/")
        page.fill("#email", admin.email)
        page.fill("#password", password)
        page.click(".sign-in-submit")
        page.wait_for_url("**/admin-dashboard/")
        for width in widths:
            page.set_viewport_size({"width": width, "height": 850})
            for path in ("/admin-dashboard/", "/admin-dashboard/accounts/", "/admin-dashboard/support/",
                         "/admin-dashboard/announcements/", "/admin-dashboard/jobs/", "/admin-dashboard/audit/",
                         "/admin-dashboard/analytics/", "/admin-dashboard/database/",
                         reverse("admin-account-detail", args=[user.pk])):
                visit(path)
        for width, path in ((1440, "/admin-dashboard/"), (390, "/login/")):
            if path == "/login/":
                page.context.clear_cookies()
            page.set_viewport_size({"width": width, "height": 900})
            visit(path)
            page.screenshot(path=f".venv/design-{width}.png", animations="disabled")
        no_js = browser.new_context(java_script_enabled=False, viewport={"width":375, "height":812})
        fallback = no_js.new_page()
        fallback.goto(base + "/")
        mobile_nav = fallback.locator(".public-mobile-nav")
        assert not mobile_nav.locator("nav").is_visible()
        mobile_nav.locator("summary").click()
        assert mobile_nav.get_by_role("link", name="Contact", exact=True).is_visible()
        mobile_nav.get_by_role("link", name="Contact", exact=True).click()
        assert fallback.url == base + "/#contact"
        no_js.close()
        assert not errors, errors
        browser.close()
    print("Chrome passed public, member and admin routes at all nine requested widths.")


if __name__ == "__main__":
    check()
