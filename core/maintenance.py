from django.contrib.auth import get_user_model
from django.urls import reverse

from administration.models import Announcement
from notifications.services import notify

def announcements():
    for announcement in Announcement.objects.filter(published=True).iterator():
        for user in get_user_model().objects.filter(is_active=True,date_joined__lte=announcement.created_at).iterator():
            notify(user.pk,f"announcement:{announcement.pk}","system",announcement.title,announcement.body,reverse("notifications"))
