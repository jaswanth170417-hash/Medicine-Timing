"""Run from an independent scheduler; exit nonzero and notify on unhealthy jobs."""
import hashlib

from django.conf import settings
from django.core.cache import cache
from django.core.mail import send_mail
from django.core.management.base import BaseCommand, CommandError
from core.health import operational_findings


class Command(BaseCommand):
    help = "Check database, cache, reminder and backup status; send a generic operator alert when unhealthy."

    def add_arguments(self, parser):
        parser.add_argument("--require-backup", action="store_true")
        parser.add_argument("--alert", action="store_true")

    def handle(self, *args, require_backup=False, alert=False, **options):
        findings = operational_findings(require_backup=require_backup)
        if not findings:
            try:
                cache.delete("operations:alert")
            except Exception:
                pass
            self.stdout.write("Operational checks passed.")
            return
        self.stderr.write("Operational failures: " + ", ".join(findings))
        if alert:
            if not settings.HEALTH_CHECK_ALERT_EMAIL:
                raise CommandError("Operator alert recipient is not configured.")
            key = hashlib.sha256(",".join(sorted(findings)).encode()).hexdigest()
            try:
                already_alerted = cache.get("operations:alert") == key
            except Exception:
                already_alerted = False
            if not already_alerted:
                try:
                    sent = send_mail("Medicine-Timing operational check failed",
                                     "One or more operational checks failed. Review the private monitoring dashboard.",
                                     settings.DEFAULT_FROM_EMAIL, [settings.HEALTH_CHECK_ALERT_EMAIL], fail_silently=False)
                    if not sent:
                        raise RuntimeError("No alert delivered")
                except Exception:
                    raise CommandError("Operational check failed and alert delivery failed.") from None
                try:
                    cache.set("operations:alert", key, timeout=3600)
                except Exception:
                    pass
        raise CommandError("Operational checks failed.")
