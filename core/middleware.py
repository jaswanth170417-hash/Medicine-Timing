from zoneinfo import ZoneInfo
from django.utils import timezone, translation

def preferences(get_response):
    def middleware(request):
        profile = getattr(request.user, "profile", None)
        language = profile.language if profile else translation.get_language()
        with timezone.override(ZoneInfo(profile.timezone) if profile else None), translation.override(language):
            response = get_response(request)
            if request.user.is_authenticated:
                response["Cache-Control"] = "private, no-store"
            return response
    return middleware
