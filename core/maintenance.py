from itertools import batched

from django.contrib.auth import get_user_model
from django.db.models import Exists, OuterRef
from django.urls import reverse

from administration.models import Announcement
from notifications.models import Notification


def announcements():
    destination = reverse("notifications")
    for announcement in Announcement.objects.filter(published=True).iterator():
        key = f"announcement:{announcement.pk}"
        delivered = Notification.objects.filter(user_id=OuterRef("pk"), key=key)
        recipients = get_user_model().objects.filter(
            is_active=True, date_joined__lte=announcement.created_at,
        ).filter(~Exists(delivered)).values_list("pk", flat=True)
        for batch in batched(recipients.iterator(), 100):
            Notification.objects.bulk_create([
                Notification(user_id=pk, key=key, kind="system", title=announcement.title,
                             body=announcement.body, url=destination) for pk in batch
            ], ignore_conflicts=True)
