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
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"), (path, page.viewport_size)

        for path in ("/","/login/","/admin/sign-in/","/register/"):
            visit(path)
        visit("/login/")
        assert page.locator('a[href="/admin/sign-in/"]').count() == 0
        page.wait_for_function("document.querySelector('.portal-emblem use').getBBox().width > 0")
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
        for width in (375,768,1366):
            page.set_viewport_size({"width":width,"height":850})
            for path in ("/dashboard/","/medicines/","/medicines/add/","/reminders/","/profile/","/appointments/",
                         "/calendar/","/inventory/","/reports/","/notifications/"):
                visit(path)
        page.set_viewport_size({"width":375,"height":812})
        page.locator("#menu-toggle").click()
        assert page.locator("#menu-toggle").get_attribute("aria-expanded") == "true"
        page.keyboard.press("Escape")
        assert page.locator("#menu-toggle").get_attribute("aria-expanded") == "false"
        button = page.locator("#read-all button")
        badge = page.locator("[data-unread]")
        page.route("**/notifications/change/", lambda route: route.abort())
        button.click()
        page.get_by_text("Could not confirm", exact=False).wait_for()
        assert badge.is_visible() and button.is_enabled()
        page.unroute("**/notifications/change/")
        button.click()
        page.get_by_text("All notifications marked as read.").wait_for()
        assert not badge.is_visible()
        visit("/notifications/")
        assert badge.count() == 0
        assert not errors, errors
        browser.close()
    print("Chrome passed for 375, 768 and 1366px, sign-in, monthly summary, rollback and persistence.")


if __name__ == "__main__":
    check()
