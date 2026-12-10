"""Route Playwright requests through Django when loopback is unavailable."""
import base64
import json
import mimetypes
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")

import django
django.setup()
from django.test import Client

client = Client()
for line in sys.stdin:
    try:
        request = json.loads(line)
        path = request["path"]
        if path.startswith("/static/"):
            file = ROOT / "static" / path.removeprefix("/static/")
            if not file.is_file() or not file.resolve().is_relative_to(ROOT / "static"):
                response = {"status":404,"headers":{},"body":""}
            else:
                response = {"status":200,"headers":{"Content-Type":mimetypes.guess_type(file.name)[0] or "application/octet-stream"},
                            "body":base64.b64encode(file.read_bytes()).decode()}
        else:
            received = client.generic(request["method"],path,base64.b64decode(request["body"]),
                                      content_type=request.get("contentType") or "application/octet-stream",
                                      SERVER_NAME="localhost", HTTP_HOST="localhost")
            body = b"".join(received.streaming_content) if received.streaming else received.content
            response = {"status":received.status_code,"headers":dict(received.headers),"body":base64.b64encode(body).decode()}
        print(json.dumps(response),flush=True)
    except Exception as error:
        print(json.dumps({"error":repr(error)}),flush=True)

