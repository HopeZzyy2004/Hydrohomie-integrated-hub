import logging

from .models import AuditLog

logger = logging.getLogger(__name__)


def record(user, action, target=""):
    AuditLog.objects.create(
        user=user if getattr(user, "pk", None) else None,
        username=(user.get_username() if getattr(user, "pk", None) else "system")[:150],
        action=action[:80],
        target=str(target)[:200],
    )


class AuditMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        user = getattr(request, "user", None)
        match = request.resolver_match
        if (request.method == "POST" and response.status_code == 302
                and user is not None and user.is_authenticated
                and match is not None and request.path.startswith("/dashboard/")
                and not getattr(request, "_audit_skip", False)):
            try:
                target = ", ".join(f"{k}={v}" for k, v in match.kwargs.items())
                record(user, match.url_name or request.path, target)
            except Exception:
                logger.exception("Could not write audit entry")
        return response