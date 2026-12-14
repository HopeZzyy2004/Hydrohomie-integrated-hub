import hmac
import json
import re

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .deviceauth import device_required
from .models import (SCOPE_INGEST, EvacuationCenter, HubHeartbeat, PublicAlert,
                     PublicAnnouncement, ZoneStatus)

MAX_BODY_BYTES = 64_000
LIMITS = {"zones": 50, "alerts": 200, "announcements": 50, "centers": 50}
ZONE_STATES = {code for code, _ in ZoneStatus.STATES}
SEVERITIES = {code for code, _ in PublicAlert.SEVERITIES}
NOTE_LEVELS = {code for code, _ in PublicAnnouncement.LEVELS}
SLUG = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
IDENT = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
PHONE = re.compile(r"^[0-9+()\- ]{0,30}$")
REPLACEABLE = ("zones", "announcements", "centers")
CLOUD_PREFIX = "cloud-"


class Invalid(Exception):
    pass


def _reply(payload, status=200):
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"
    response["X-Robots-Tag"] = "noindex"
    return response


def _text(obj, key, max_len, required=True):
    value = obj.get(key)
    if value is None or value == "":
        if required:
            raise Invalid(f"{key} is required")
        return ""
    if not isinstance(value, str) or len(value) > max_len:
        raise Invalid(f"{key} must be text of at most {max_len} characters")
    return value.strip()


def _slug(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or len(value) > 40 or not SLUG.match(value):
        raise Invalid(f"{key} must be a lowercase slug such as zone-1")
    return value


def _ident(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not IDENT.match(value):
        raise Invalid(f"{key} must be 1-64 letters, digits or . _ : -")
    return value


def _when(obj, key, required=True):
    value = obj.get(key)
    if value is None or value == "":
        if required:
            raise Invalid(f"{key} is required")
        return None
    try:
        parsed = parse_datetime(value) if isinstance(value, str) else None
    except ValueError:
        parsed = None
    if parsed is None or timezone.is_naive(parsed):
        raise Invalid(f"{key} must be an ISO 8601 time with a timezone")
    return parsed


def _level(obj):
    value = obj.get("level_cm")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not 0 <= value <= 1000:
        raise Invalid("level_cm must be a number from 0 to 1000")
    return round(float(value), 1)


def _num(value, name, limit):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not -limit <= value <= limit:
        raise Invalid(f"{name} must be a number from -{limit} to {limit}")
    return round(float(value), 6)


def _latlng(obj, required):
    if not required and obj.get("lat") is None and obj.get("lng") is None:
        return None, None
    return _num(obj.get("lat"), "lat", 90), _num(obj.get("lng"), "lng", 180)


def _path(obj):
    value = obj.get("path")
    if value is None:
        return []
    if not isinstance(value, list) or len(value) > 30:
        raise Invalid("path must be a list of at most 30 points")
    points = []
    for point in value:
        if not isinstance(point, (list, tuple)) or len(point) != 2:
            raise Invalid("each path point must be [lat, lng]")
        points.append([_num(point[0], "path lat", 90), _num(point[1], "path lng", 180)])
    return points


def _count(obj, key, default):
    value = obj.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 100_000:
        raise Invalid(f"{key} must be a whole number from 0 to 100000")
    return value


def _apply(data):
    counts = {}
    replace = data.get("replace", [])
    if not isinstance(replace, list) or any(item not in REPLACEABLE for item in replace):
        raise Invalid("replace may only list zones, announcements and centers")
    for name, limit in LIMITS.items():
        items = data.get(name, [])
        if not isinstance(items, list) or len(items) > limit:
            raise Invalid(f"{name} must be a list of at most {limit} items")
        if not all(isinstance(item, dict) for item in items):
            raise Invalid(f"every item in {name} must be an object")
        counts[name] = len(items)

    zone_keys, note_ids, center_ids = [], [], []

    for z in data.get("zones", []):
        state = z.get("state")
        if state not in ZONE_STATES:
            raise Invalid("zone state is not recognised")
        key = _slug(z, "key")
        zone_keys.append(key)
        level = _level(z)
        lat, lng = _latlng(z, False)
        old = ZoneStatus.objects.filter(key=key).first()
        previous = None
        if old is not None:
            previous = old.level_cm if old.level_cm != level else old.prev_level_cm
        defaults = {"name": _text(z, "name", 80), "state": state, "level_cm": level,
                    "measured_at": _when(z, "measured_at"), "prev_level_cm": previous}
        if lat is not None:
            defaults.update(latitude=lat, longitude=lng, road_path=_path(z))
        ZoneStatus.objects.update_or_create(key=key, defaults=defaults)

    for a in data.get("alerts", []):
        severity = a.get("severity")
        if severity not in SEVERITIES:
            raise Invalid("alert severity is not recognised")
        PublicAlert.objects.update_or_create(
            external_id=_ident(a, "id"),
            defaults={"zone_key": _slug(a, "zone_key"), "zone_name": _text(a, "zone_name", 80),
                      "severity": severity, "started_at": _when(a, "started_at"),
                      "ended_at": _when(a, "ended_at", required=False),
                      "summary": _text(a, "summary", 300, required=False)},
        )

    for n in data.get("announcements", []):
        active = n.get("active", True)
        if not isinstance(active, bool):
            raise Invalid("active must be true or false")
        level = n.get("level", "info")
        if level not in NOTE_LEVELS:
            raise Invalid("announcement level is not recognised")
        ident = _ident(n, "id")
        if ident.startswith(CLOUD_PREFIX):
            raise Invalid(f"announcement ids starting with {CLOUD_PREFIX} are reserved for the public site")
        note_ids.append(ident)
        PublicAnnouncement.objects.update_or_create(
            external_id=ident,
            defaults={"title": _text(n, "title", 120), "body": _text(n, "body", 2000),
                      "published_at": _when(n, "published_at"), "is_active": active,
                      "level": level},
        )

    for c in data.get("centers", []):
        is_open = c.get("open", True)
        if not isinstance(is_open, bool):
            raise Invalid("open must be true or false")
        phone = _text(c, "phone", 30, required=False)
        if not PHONE.match(phone):
            raise Invalid("phone may only contain digits, spaces and + ( ) -")
        lat, lng = _latlng(c, True)
        ident = _ident(c, "id")
        center_ids.append(ident)
        EvacuationCenter.objects.update_or_create(
            external_id=ident,
            defaults={"name": _text(c, "name", 120), "address": _text(c, "address", 250, required=False),
                      "latitude": lat, "longitude": lng, "capacity": _count(c, "capacity", 100),
                      "occupied": _count(c, "occupied", 0), "is_open": is_open,
                      "contact_phone": phone},
        )

    if "zones" in replace:
        ZoneStatus.objects.exclude(key__in=zone_keys).delete()
    if "announcements" in replace:
        (PublicAnnouncement.objects.exclude(external_id__in=note_ids)
         .exclude(external_id__startswith=CLOUD_PREFIX).update(is_active=False))
    if "centers" in replace:
        EvacuationCenter.objects.exclude(external_id__in=center_ids).delete()

    HubHeartbeat.objects.update_or_create(
        pk=1,
        defaults={"last_seen": timezone.now(), "hub_sent_at": _when(data, "sent_at", required=False)},
    )
    return counts


def _process(request):
    try:
        declared = int(request.META.get("CONTENT_LENGTH") or 0)
    except ValueError:
        declared = 0
    if declared > MAX_BODY_BYTES:
        return _reply({"ok": False, "error": "payload too large"}, 413)

    try:
        data = json.loads(request.body)
    except ValueError:
        return _reply({"ok": False, "error": "body must be JSON"}, 400)
    if not isinstance(data, dict) or data.get("schema") != 1:
        return _reply({"ok": False, "error": "body must be a JSON object with schema 1"}, 400)

    try:
        with transaction.atomic():
            counts = _apply(data)
    except Invalid as error:
        return _reply({"ok": False, "error": str(error)}, 400)
    return _reply({"ok": True, "received": counts})


_device_ingest = device_required(SCOPE_INGEST)(_process)


@csrf_exempt
@require_POST
def ingest(request):
    # A hub laptop with its own device token (hh_...) is checked, limited and logged per device.
    if request.headers.get("Authorization", "").startswith("Bearer hh_"):
        return _device_ingest(request)

    # Older shared token, kept so existing hubs keep working until they are enrolled.
    expected = getattr(settings, "INGEST_TOKEN", "")
    if not expected:
        return _reply({"ok": False, "error": "ingest is not enabled"}, 403)

    header = request.headers.get("Authorization", "")
    supplied = header[7:] if header.startswith("Bearer ") else ""
    if not hmac.compare_digest(supplied.encode(), expected.encode()):
        response = _reply({"ok": False, "error": "unauthorized"}, 401)
        response["WWW-Authenticate"] = "Bearer"
        return response
    return _process(request)
