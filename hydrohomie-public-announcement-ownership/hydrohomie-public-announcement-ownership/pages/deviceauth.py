import hmac
from functools import wraps

from django.conf import settings
from django.http import JsonResponse
from django.utils import timezone

from .models import DeviceToken, hash_secret
from .ratelimit import blocked, hit, record
from .security import audit, client_ip

FAIL_LIMIT = 20
FAIL_WINDOW = 300


def reply(payload, status=200):
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"
    response["X-Robots-Tag"] = "noindex"
    return response


def authenticate(request):
    """Return the active DeviceToken for the request, or None. One generic failure path."""
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return None
    parsed = DeviceToken.parse(header[7:].strip())
    if parsed is None:
        return None
    prefix, secret = parsed
    device = DeviceToken.objects.filter(
        prefix=prefix, is_active=True, revoked_at__isnull=True).first()
    if device is None:
        hmac.compare_digest(hash_secret(secret), "0" * 64)
        return None
    return device if device.verify_secret(secret) else None


def device_required(scope=None):
    def decorator(view):
        @wraps(view)
        def wrapped(request, *args, **kwargs):
            ip = client_ip(request)
            ident = ip or "unknown"
            if blocked("authfail", ident, FAIL_LIMIT, FAIL_WINDOW):
                return reply({"ok": False, "error": "too many failed attempts"}, 429)
            device = authenticate(request)
            if device is None:
                record("authfail", ident, FAIL_WINDOW)
                response = reply({"ok": False, "error": "unauthorized"}, 401)
                response["WWW-Authenticate"] = "Bearer"
                return response
            if scope and not device.has_scope(scope):
                audit(device.name, "device.scope_denied", target=scope, ip=ip)
                return reply({"ok": False, "error": "forbidden"}, 403)
            limit = getattr(settings, "DEVICE_RATE_LIMIT_PER_MINUTE", 600)
            if not hit("device", device.pk, limit, 60):
                return reply({"ok": False, "error": "rate limit reached"}, 429)
            now = timezone.now()
            if device.last_used_at is None or (now - device.last_used_at).total_seconds() > 60:
                DeviceToken.objects.filter(pk=device.pk).update(
                    last_used_at=now, last_ip=ip or None)
            request.device = device
            return view(request, *args, **kwargs)
        return wrapped
    return decorator
