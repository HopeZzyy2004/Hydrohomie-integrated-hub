import json

from django.db import transaction
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST

from .deviceauth import device_required, reply
from .models import (SCOPE_INGEST, SCOPE_STAFF_ADMIN, SCOPE_SYNC, DeviceToken,
                     EnrollmentCode, hash_secret)
from .ratelimit import hit
from .security import audit, client_ip

MAX_BODY_BYTES = 2_000
ENROLL_PER_IP = 5
ENROLL_GLOBAL = 60
ENROLL_WINDOW = 15 * 60


@csrf_exempt
@require_POST
def enroll(request):
    ip = client_ip(request)
    ident = ip or "unknown"
    if not hit("enroll", ident, ENROLL_PER_IP, ENROLL_WINDOW) or \
            not hit("enroll", "global", ENROLL_GLOBAL, ENROLL_WINDOW):
        return reply({"ok": False, "error": "too many attempts"}, 429)

    try:
        declared = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        declared = 0
    if declared > MAX_BODY_BYTES:
        return reply({"ok": False, "error": "payload too large"}, 413)
    try:
        data = json.loads(request.body[:MAX_BODY_BYTES + 1])
    except ValueError:
        return reply({"ok": False, "error": "body must be JSON"}, 400)
    if not isinstance(data, dict):
        return reply({"ok": False, "error": "body must be a JSON object"}, 400)

    code, name = data.get("code"), data.get("device_name")
    if not isinstance(code, str) or len(code) > 40:
        return reply({"ok": False, "error": "invalid or expired code"}, 400)
    if not isinstance(name, str) or not name.strip() or len(name.strip()) > 80 \
            or not name.strip().isprintable():
        return reply({"ok": False, "error": "device_name must be 1-80 printable characters"}, 400)
    name = name.strip()

    now = timezone.now()
    with transaction.atomic():
        row = (EnrollmentCode.objects.select_for_update()
               .filter(code_hash=hash_secret(EnrollmentCode.normalize(code)),
                       used_at__isnull=True, expires_at__gt=now).first())
        if row is None:
            audit("anonymous", "enroll.failed", ip=ip)
            return reply({"ok": False, "error": "invalid or expired code"}, 400)
        scopes = [SCOPE_INGEST, SCOPE_SYNC]
        if row.grants_staff_admin:
            scopes.append(SCOPE_STAFF_ADMIN)
        device, token = DeviceToken.issue(name, scopes)
        row.used_at = now
        row.device = device
        row.save(update_fields=["used_at", "device"])
        audit(name, "enroll.success", target=device.prefix, ip=ip, scopes=scopes)
    return reply({"ok": True, "token": token, "device_id": device.prefix, "scopes": scopes})


@require_GET
@device_required()
def ping(request):
    device = request.device
    return reply({"ok": True, "device": device.name, "device_id": device.prefix,
                  "scopes": device.scopes, "server_time": timezone.now().isoformat(timespec="seconds")})
