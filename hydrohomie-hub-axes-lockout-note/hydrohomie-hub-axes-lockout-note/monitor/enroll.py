import json
import socket
import urllib.error
import urllib.request
from urllib.parse import urlparse

from django.conf import settings
from dotenv import set_key

from . import envsettings


class EnrollError(Exception):
    pass


def default_device_name():
    name = "".join(ch for ch in (socket.gethostname() or "") if ch.isprintable()).strip()[:80]
    return name or "Hub laptop"


def site_problem():
    url = settings.PUBLIC_SITE_URL
    if not url:
        return "PUBLIC_SITE_URL is missing in .env."
    parsed = urlparse(url)
    local = parsed.hostname in ("localhost", "127.0.0.1")
    if not parsed.hostname or not (parsed.scheme == "https" or (parsed.scheme == "http" and local)):
        return "PUBLIC_SITE_URL must be a full address starting with https://."
    return ""


def endpoint():
    return settings.PUBLIC_SITE_URL.rstrip("/") + "/api/device/v1/enroll/"


def request_token(url, code, name, timeout=15):
    """Trade a one-time enrollment code for this laptop's own token."""
    request = urllib.request.Request(
        url, data=json.dumps({"code": code, "device_name": name}).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "HydroHomie-Hub/1"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # nosec B310 - address checked by site_problem
            body = json.loads(response.read(5000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        hints = {400: "the code is wrong, already used or expired",
                 429: "too many attempts, wait 15 minutes"}
        raise EnrollError(f"HTTP {exc.code} from the public site ({hints.get(exc.code, 'unexpected answer')}).") from None
    except (urllib.error.URLError, OSError) as exc:
        raise EnrollError(f"Cannot reach the public site: {exc}") from None
    except ValueError:
        raise EnrollError("The public site sent an answer that could not be read.") from None
    token = body.get("token") if isinstance(body, dict) else None
    if not isinstance(token, str) or not token.startswith("hh_") or body.get("ok") is not True:
        raise EnrollError("The public site did not return a token.")
    return body


def save_token(token):
    path = envsettings.env_path()
    path.touch(exist_ok=True)
    set_key(str(path), "PUBLIC_SITE_TOKEN", token, quote_mode="always")
