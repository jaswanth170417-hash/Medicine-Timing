"""Validate the privileged storage origin before sending backend credentials."""
import re
from urllib.parse import urlsplit

_HOST = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)+")


def storage_origin(value, custom_host=""):
    message = "Configure an HTTPS Supabase project origin or an explicitly trusted custom hostname."
    if not isinstance(value, str) or not value or any(ord(c) < 33 or ord(c) > 126 for c in value):
        raise ValueError(message)
    try:
        parsed = urlsplit(value)
        host = parsed.hostname or ""
        if (parsed.scheme != "https" or not _HOST.fullmatch(host)
                or parsed.username is not None or parsed.password is not None
                or parsed.port not in (None, 443) or parsed.path not in ("", "/")
                or parsed.query or parsed.fragment or "?" in value or "#" in value
                or parsed.netloc.lower() not in {host, f"{host}:443"}):
            raise ValueError(message)
        project_host = host.endswith(".supabase.co") and host.count(".") == 2
        if not project_host and (not custom_host or host != custom_host.lower()):
            raise ValueError(message)
    except ValueError:
        raise ValueError(message) from None
    return f"https://{host}"
