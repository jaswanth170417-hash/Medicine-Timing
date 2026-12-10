from notifications.models import Notification

def notify(user_id, key, kind, title, body, url):
    notification, _ = Notification.objects.get_or_create(
        user_id=user_id, key=key, defaults={"kind": kind, "title": title, "body": body, "url": url})
    return notification
