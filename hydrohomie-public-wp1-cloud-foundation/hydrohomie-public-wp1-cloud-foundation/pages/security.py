import ipaddress
import logging

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse

from .models import AuditLog
from .ratelimit import blocked, record

logger = logging.getLogger(__name__)

ADMIN_LOGIN_PATH = "/admin/login/"
ADMIN_LOGIN_LIMIT = 5
ADMIN_LOGIN_WINDOW = 15 * 60


def client_ip(request):
    """Real client address. Counts back from the right of X-Forwarded-For so a
    forged left-hand entry is ignored. Returns "" if no valid address is found."""
    candidate = request.META.get("REMOTE_ADDR", "")
    count = getattr(settings, "TRUSTED_PROXY_COUNT", 0)
    if count > 0:
        header = request.META.get("HTTP_X_FORWARDED_FOR", "")
        parts = [p.strip() for p in header.split(",") if p.strip()]
        if len(parts) >= count:
            candidate = parts[-count]
    try:
        return str(ipaddress.ip_address(candidate))
    except ValueError:
        return ""


def audit(actor, action, target="", ip="", **detail):
    """Append one line to the audit log. A logging failure never breaks the request."""
    try:
        with transaction.atomic():
            AuditLog.objects.create(
                actor=str(actor)[:80], action=action[:60], target=str(target)[:120],
                ip=ip or None, detail=detail)
    except Exception:  # pragma: no cover
        logger.exception("Could not write audit log entry %s", action)


class AdminLoginThrottleMiddleware:
    """Locks the Django admin sign-in for an address after repeated failures."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method != "POST" or request.path != ADMIN_LOGIN_PATH:
            return self.get_response(request)
        ip = client_ip(request) or "unknown"
        if blocked("adminlogin", ip, ADMIN_LOGIN_LIMIT, ADMIN_LOGIN_WINDOW):
            audit("anonymous", "admin.login.blocked", ip=ip if ip != "unknown" else "")
            response = HttpResponse("Too many sign-in attempts. Try again in 15 minutes.",
                                    status=429, content_type="text/plain")
            response["Retry-After"] = str(ADMIN_LOGIN_WINDOW)
            return response
        response = self.get_response(request)
        if response.status_code != 302:
            record("adminlogin", ip, ADMIN_LOGIN_WINDOW)
            audit("anonymous", "admin.login.failed", ip=ip if ip != "unknown" else "")
        return response
