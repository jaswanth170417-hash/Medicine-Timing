from django.core.management.base import BaseCommand
from reminders.tasks import tick

class Command(BaseCommand):
    help = "Reconcile reminders and in-app notifications without a broker."

    def handle(self, *args, **options):
        tick.run(queue_delivery=False)
        self.stdout.write(self.style.SUCCESS("Reminder reconciliation completed."))
