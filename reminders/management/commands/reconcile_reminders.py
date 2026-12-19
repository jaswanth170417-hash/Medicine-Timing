import logging
import time

from django.core.cache import cache
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from notifications.tasks import dispatch
from reminders.tasks import tick

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    help = "Reconcile reminders and in-app notifications without a broker."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Reconcile and dispatch every minute.")

    def handle(self, *args, **options):
        if options["watch"]:
            while True:
                close_old_connections()
                try:
                    minute = int(timezone.now().timestamp()) // 60
                    if cache.add(f"reminder-tick:{minute}", 1, timeout=120):
                        tick.run(queue_delivery=False)
                        dispatch.run()
                except Exception as exc:
                    logger.error("Reminder processing failed (%s)", type(exc).__name__)
                finally:
                    close_old_connections()
                time.sleep(60)
        tick.run(queue_delivery=False)
        self.stdout.write(self.style.SUCCESS("Reminder reconciliation completed."))
