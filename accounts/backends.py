from django.contrib.auth.backends import ModelBackend
from accounts.models import User


class CareBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)
        if username is None or password is None:
            return None
        user = User.objects.select_related("profile", "preferences", "channels", "verified").filter(username=username).first()
        if user is None and "@" in username:
            user = (
                User.objects.select_related("profile", "preferences", "channels", "verified")
                .filter(email__iexact=username)
                .exclude(role=User.Role.CHILD)
                .first()
            )
        if user is None:
            User().set_password(password)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None

    def get_user(self, user_id):
        try:
            user = User.objects.select_related("profile", "preferences", "channels", "verified").get(pk=user_id)
        except User.DoesNotExist:
            return None
        return user if self.user_can_authenticate(user) else None
