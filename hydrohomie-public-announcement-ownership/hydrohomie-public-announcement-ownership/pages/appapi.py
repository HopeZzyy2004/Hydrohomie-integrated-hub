"""Read-only JSON API for the resident phone app, served under /api/app/.

Sign-in, sign-up and help requests are not open yet; those routes answer with a clear message.
"""
import threading
import time
from datetime import timedelta
from datetime import timezone as dt_timezone

from django.conf import settings
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET

from .models import EvacuationCenter, HubHeartbeat, PublicAlert, PublicAnnouncement, ZoneStatus

ALERT_WINDOW = timedelta(hours=24)
NOTE_WINDOW = timedelta(days=7)
APP_STATUS = {"alert": "danger", "watch": "rising"}
ALERT_LEVEL = {"alert": "danger", "watch": "warning"}

_lock = threading.Lock()
_cache = {"at": 0.0, "data": None}


def iso(value):
    return value.astimezone(dt_timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def _reply(payload, status=200):
    response = JsonResponse(payload, status=status)
    response["Cache-Control"] = "no-store"
    return response


def _meters(cm):
    return None if cm is None else round(min(3.0, max(0.0, cm / 100.0)), 2)


def _path(zone):
    points = [p for p in (zone.road_path or []) if isinstance(p, (list, tuple)) and len(p) == 2]
    if len(points) >= 2:
        return points
    return [[zone.latitude, zone.longitude - 0.0003], [zone.latitude, zone.longitude + 0.0003]]


def _sensors(now):
    beat = HubHeartbeat.objects.filter(pk=1).first()
    hub_live = beat is not None and now - beat.last_seen <= timedelta(minutes=settings.LIVE_STALE_MINUTES)
    out = []
    zones = ZoneStatus.objects.filter(latitude__isnull=False, longitude__isnull=False)
    for zone in zones:
        level, prev = _meters(zone.level_cm), _meters(zone.prev_level_cm)
        trend = "steady"
        if level is not None and prev is not None:
            trend = "rising" if level > prev + 0.02 else ("falling" if level < prev - 0.02 else "steady")
        out.append({
            "id": zone.key, "name": zone.name, "lat": zone.latitude, "lng": zone.longitude,
            "path": _path(zone), "zoneRadius": 140, "level": level, "prev": prev,
            "status": APP_STATUS.get(zone.state, "normal"), "trend": trend,
            "online": hub_live and zone.state not in ("offline", "unknown"),
            "battery": None, "updatedAt": iso(zone.measured_at),
        })
    return out


def _alerts(now):
    since = now - ALERT_WINDOW
    items = []
    rows = PublicAlert.objects.filter(
        Q(ended_at__isnull=True) | Q(started_at__gte=since) | Q(ended_at__gte=since))[:100]
    for a in rows:
        items.append({
            "id": f"al-{a.pk}", "ts": iso(a.started_at), "level": ALERT_LEVEL.get(a.severity, "danger"),
            "sensorId": a.zone_key, "title": f"Flood alert \u00b7 {a.zone_name}",
            "body": "Water is high here. The road may be flooded and impassable. Avoid the area."})
        if a.ended_at:
            items.append({
                "id": f"ac-{a.pk}", "ts": iso(a.ended_at), "level": "clear", "sensorId": a.zone_key,
                "title": f"All clear \u00b7 {a.zone_name}",
                "body": "Water level is back to normal. The road should be passable."})
    notes = PublicAnnouncement.objects.filter(is_active=True, published_at__gte=now - NOTE_WINDOW)[:20]
    for n in notes:
        items.append({"id": f"an-{n.pk}", "ts": iso(n.published_at), "level": n.level,
                      "sensorId": None, "title": n.title[:80], "body": n.body[:300]})
    items.sort(key=lambda i: i["ts"], reverse=True)
    return items[:100]


def _centers():
    return [{"id": f"ec-{c.pk}", "name": c.name, "lat": c.latitude, "lng": c.longitude,
             "capacity": c.capacity, "occupied": min(c.occupied, c.capacity), "open": c.is_open,
             "address": c.address, "phone": c.contact_phone}
            for c in EvacuationCenter.objects.all()]


def snapshot():
    """Build the public state once every few seconds, however many phones ask."""
    ttl = getattr(settings, "APP_STATE_CACHE_SECONDS", 2)
    with _lock:
        if ttl and _cache["data"] is not None and time.monotonic() - _cache["at"] < ttl:
            return _cache["data"]
    now = timezone.now()
    data = {"sensors": _sensors(now), "centers": _centers(), "alerts": _alerts(now),
            "serverTime": iso(now)}
    with _lock:
        _cache.update(at=time.monotonic(), data=data)
    return data


@require_GET
def health(request):
    return _reply({"ok": True, "name": "hydrohomie", "time": iso(timezone.now())})


@require_GET
def state(request):
    return _reply(snapshot())


@csrf_exempt
def closed(request, *args, **kwargs):
    return _reply({"error": "Sign-in and help requests are not open yet. "
                            "Call the barangay hotline for emergencies."}, 503)


@csrf_exempt
def not_signed_in(request):
    return _reply({"error": "not signed in"}, 401)
