import json
import uuid
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import FileResponse
from django.shortcuts import redirect

def remote(method, path, data=None, content_type="application/json"):
    req = Request(settings.SUPABASE_URL + "/storage/v1/" + path, data=data, method=method,
                  headers={"Authorization": "Bearer " + settings.SUPABASE_STORAGE_KEY,
                           "apikey": settings.SUPABASE_STORAGE_KEY, "Content-Type": content_type})
    with urlopen(req, timeout=15) as response:
        return json.load(response)

def save(bucket, owner, data, suffix, content_type):
    name = f"{owner}/{uuid.uuid4().hex}.{suffix}"
    if settings.SUPABASE_URL:
        remote("POST", f"object/{bucket}/{name}", data.read(), content_type)
    elif settings.DEBUG or settings.PRIVATE_MEDIA_ROOT:
        default_storage.save(f"{bucket}/{name}", data)
    else:
        raise RuntimeError("Private storage is not configured")
    return name

def serve(bucket, name, download=False, download_name=None):
    if settings.SUPABASE_URL:
        result = remote("POST", f"object/sign/{bucket}/{quote(name)}", b'{"expiresIn":60}')
        response = redirect(settings.SUPABASE_URL + "/storage/v1" + result["signedURL"])
    else:
        filename = Path(download_name or "medicine-timing.pdf").name if download else Path(name).name
        response = FileResponse(default_storage.open(f"{bucket}/{name}"),
                                as_attachment=download, filename=filename)
    response["Cache-Control"] = "private, no-store"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Content-Type-Options"] = "nosniff"
    return response

def remove(bucket, name):
    if name and settings.SUPABASE_URL:
        remote("DELETE", f"object/{bucket}/{quote(name)}")
    elif name:
        default_storage.delete(f"{bucket}/{name}")

