"""JSON API for the HydroHomie resident phone app, served under /api/app/.

Residents sign in with their own accounts and a per-phone token. Staff accounts and
roles are not involved. Nothing here can read or change staff pages.
"""
import functools
import hashlib
import ipaddress
import json
import re
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import CommonPasswordValidator, NumericPasswordValidator
from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt

from . import sos as sos_rules
from .audit import record
from .crypto import phone_index
from .models import (
    Alert, AlertThreshold, Announcement, AppAccount, AppToken, EvacuationCenter,
    Resident, ResidentConversation, ResidentMessage, SensorNode, SosRequest,
)

OFFLINE_AFTER = timedelta(seconds=120)
ALERT_WINDOW = timedelta(hours=24)
NOTE_WINDOW = timedelta(days=7)
USERNAME_RE = re.compile(r"^[a-z0-9._-]{3,40}$")
MIN_PASSWORD = 8
TOKEN_MAX_IDLE = timedelta(days=90)   # a phone not used for 90 days must sign in again
TOKEN_MAX_AGE = timedelta(days=30)
SOS_KINDS = {"Trapped", "Need evacuation", "Medical help", "Other"}


def password_problem(password):
    """None if the password is acceptable, otherwise a message for the resident."""
    if len(password) < MIN_PASSWORD or len(password) > 128:
        return f"Password must be between {MIN_PASSWORD} and 128 characters."
    if not re.search(r"[A-Za-z]", password):
        return "Password must include at least one letter."
    if not re.search(r"[0-9]", password):
        return "Password must include at least one number."
    if not re.search(r"[^A-Za-z0-9\s]", password):
        return "Password must include at least one special character."
    try:
        CommonPasswordValidator().validate(password)
        NumericPasswordValidator().validate(password)
    except ValidationError as exc:
        return exc.messages[0]
    return None
_DUMMY_HASH = []


def _clean(value, limit):
    return str(value if value is not None else "").strip()[:limit]


def _number(value):
    if isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def _err(message, status):
    return JsonResponse({"error": message}, status=status)


def _token_hash(key):
    return hashlib.sha256(key.encode()).hexdigest()


def _client_ip(request):
    remote = request.META.get("REMOTE_ADDR", "")
    try:
        remote_ip = ipaddress.ip_address(remote)
    except ValueError:
        return remote[:64]

    trusted = set()
    for value in settings.TRUSTED_PROXY_IPS:
        try:
            trusted.add(ipaddress.ip_address(value))
        except ValueError:
            continue
    if remote_ip not in trusted:
        return remote_ip.compressed

    proxy_client = request.META.get("HTTP_X_HH_CLIENT_IP", "").strip()
    if proxy_client:
        try:
            return ipaddress.ip_address(proxy_client).compressed
        except ValueError:
            pass

    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    for value in reversed(forwarded.split(",")):
        try:
            candidate = ipaddress.ip_address(value.strip())
        except ValueError:
            continue
        if candidate not in trusted:
            return candidate.compressed
    return remote_ip.compressed


def _throttled(scope, ident, limit, seconds):
    """Count a hit. True when this caller is over the limit."""
    key = f"hhapp:{scope}:{hashlib.sha256(str(ident).encode()).hexdigest()[:24]}"
    cache.add(key, 0, seconds)
    try:
        return cache.incr(key) > limit
    except ValueError:
        cache.set(key, 1, seconds)
        return False


def _run(view, methods, request, args, kwargs):
    if request.method not in methods:
        return _err("method not allowed", 405)
    request.json = {}
    if request.method == "POST" and request.body:
        if len(request.body) > 20000:
            return _err("request too large", 413)
        try:
            parsed = json.loads(request.body)
        except ValueError:
            return _err("invalid JSON", 400)
        request.json = parsed if isinstance(parsed, dict) else {}
    return view(request, *args, **kwargs)


def api(methods):
    """JSON in, JSON out, no cookies and no CSRF (the token is the credential)."""
    def wrap(view):
        @csrf_exempt
        @functools.wraps(view)
        def inner(request, *args, **kwargs):
            response = _run(view, methods, request, args, kwargs)
            response["Cache-Control"] = "no-store"
            return response
        return inner
    return wrap


def _account_from(request):
    header = request.META.get("HTTP_AUTHORIZATION", "")
    if not header.startswith("Bearer "):
        return None, None
    token = AppToken.objects.select_related("account__resident").filter(
        key_hash=_token_hash(header[7:].strip()), account__is_active=True).first()
    if token is None:
        return None, None
    now = timezone.now()
    if now - token.last_used > TOKEN_MAX_IDLE or now - token.created_at > TOKEN_MAX_AGE:
        token.delete()
        return None, None
    if now - token.last_used > timedelta(minutes=5):
        AppToken.objects.filter(pk=token.pk).update(last_used=now)
    return token.account, token


def needs_login(view):
    @functools.wraps(view)
    def inner(request, *args, **kwargs):
        account, token = _account_from(request)
        if account is None:
            return _err("not signed in", 401)
        request.account, request.token = account, token
        return view(request, *args, **kwargs)
    return inner


def _user(account):
    resident = account.resident
    return {
        "id": str(account.pk), "username": account.username, "name": resident.full_name,
        "phone": resident.phone_number, "address": resident.address,
        "emergencyContact": account.emergency_contact, "role": "resident",
        "verified": account.is_verified,
    }


def _issue_token(account):
    key = secrets.token_urlsafe(32)
    AppToken.objects.create(account=account, key_hash=_token_hash(key))
    # Keep at most 5 phones signed in per account.
    old = AppToken.objects.filter(account=account).order_by("-last_used").values_list("pk", flat=True)[5:]
    AppToken.objects.filter(pk__in=list(old)).delete()
    return key


# ---------- public data ----------
def _path(node):
    points = []
    for line in node.road_path.splitlines():
        parts = [p.strip() for p in line.split(",")]
        if len(parts) == 2:
            lat, lng = _number(parts[0]), _number(parts[1])
            if lat is not None and lng is not None:
                points.append([lat, lng])
    if len(points) >= 2:
        return points
    # No road drawn yet: a short stretch (about 60 m) through the sensor so the map still works.
    return [[node.latitude, node.longitude - 0.0003], [node.latitude, node.longitude + 0.0003]]


def _sensors(now):
    active = {a.node_id for a in Alert.objects.filter(status=Alert.Status.ACTIVE)}
    thresholds = {t.node_id: t for t in AlertThreshold.objects.filter(is_active=True)}
    out = []
    nodes = SensorNode.objects.filter(is_active=True, latitude__isnull=False, longitude__isnull=False)
    for node in nodes:
        recent = list(node.readings.all()[:2])
        latest = recent[0] if recent else None
        online = node.last_seen is not None and now - node.last_seen <= OFFLINE_AFTER
        threshold = thresholds.get(node.pk)
        high = latest is not None and (
            latest.float_triggered
            or (latest.distance_cm is not None and threshold is not None
                and latest.distance_cm <= threshold.alert_distance_cm))
        if node.pk in active:
            status = "danger"
        elif high:
            status = "rising"
        else:
            status = "normal"

        def level_of(reading):
            if node.sensor_height_cm is None or reading is None or reading.distance_cm is None:
                return None
            return round(min(3.0, max(0.0, (node.sensor_height_cm - reading.distance_cm) / 100.0)), 2)

        level, prev = level_of(latest), level_of(recent[1] if len(recent) > 1 else None)
        trend = "steady"
        if level is not None and prev is not None:
            trend = "rising" if level > prev + 0.02 else ("falling" if level < prev - 0.02 else "steady")
        out.append({
            "id": node.node_id, "name": node.public_name or node.name,
            "lat": node.latitude, "lng": node.longitude, "path": _path(node), "zoneRadius": 140,
            "level": level, "prev": prev, "status": status, "trend": trend, "online": online,
            "battery": None,
            "updatedAt": sos_rules.iso(latest.created_at if latest else (node.last_seen or node.created_at)),
        })
    return out


def _alerts(now):
    since = now - ALERT_WINDOW
    items = []
    rows = (Alert.objects.select_related("node")
            .filter(node__is_active=True)
            .filter(Q(status=Alert.Status.ACTIVE) | Q(created_at__gte=since) | Q(resolved_at__gte=since)))
    for a in rows[:100]:
        name = a.node.public_name or a.node.name
        items.append({
            "id": f"al-{a.pk}", "ts": sos_rules.iso(a.created_at), "level": "danger", "sensorId": a.node.node_id,
            "title": f"Flood alert · {name}",
            "body": "Water is high here. The road may be flooded and impassable. Avoid the area."})
        if a.resolved_at:
            items.append({
                "id": f"ac-{a.pk}", "ts": sos_rules.iso(a.resolved_at), "level": "clear", "sensorId": a.node.node_id,
                "title": f"All clear · {name}",
                "body": "Water level is back to normal. The road should be passable."})
    notes = Announcement.objects.filter(is_active=True, publish_to_app=True, created_at__gte=now - NOTE_WINDOW)[:20]
    for n in notes:
        items.append({"id": f"an-{n.pk}", "ts": sos_rules.iso(n.created_at), "level": n.level,
                      "sensorId": None, "title": n.title[:80], "body": n.body[:300]})
    items.sort(key=lambda i: i["ts"], reverse=True)
    return items[:100]


def _centers():
    return [{"id": f"ec-{c.pk}", "name": c.name, "lat": c.latitude, "lng": c.longitude,
             "capacity": c.capacity, "occupied": min(c.occupied, c.capacity), "open": c.is_open,
             "address": c.address, "phone": c.contact_phone}
            for c in EvacuationCenter.objects.all()]


# ---------- endpoints ----------
@api(("GET",))
def health(request):
    return JsonResponse({"ok": True, "name": "hydrohomie", "time": sos_rules.iso(timezone.now())})


@api(("GET",))
def state(request):
    now = timezone.now()
    data = {"sensors": _sensors(now), "centers": _centers(), "alerts": _alerts(now),
            "serverTime": sos_rules.iso(now)}
    account, _ = _account_from(request)
    if account is not None:
        active = sos_rules.active_for(account)
        data["me"] = {"user": _user(account), "activeSos": sos_rules.serialize(active) if active else None}
    return JsonResponse(data)


@api(("POST",))
def register(request):
    client_ip = _client_ip(request)
    if _throttled("register-ip", client_ip, 20, 3600):
        return _err("Too many sign-ups from this connection. Try again later.", 429)
    b = request.json
    username = _clean(b.get("username"), 40).lower()
    name, password = _clean(b.get("name"), 150), str(b.get("password") or "")
    phone = sos_rules.normalize_phone(b.get("phone"))
    if not name or not username or not b.get("phone"):
        return _err("name, username, phone and a password are required", 400)
    if phone is None:
        return _err("Enter a Philippine mobile number like 0917 123 4567.", 400)
    if _throttled("register-phone", phone_index(phone), 3, 86400):
        return _err("Too many sign-up attempts for this number. Contact the barangay office.", 429)
    if not USERNAME_RE.match(username):
        return _err("Username: 3 to 40 letters, numbers, dots, dashes or underscores.", 400)
    problem = password_problem(password)
    if problem:
        return _err(problem, 400)
    try:
        with transaction.atomic():
            if AppAccount.objects.filter(username=username).exists():
                return _err("username already taken", 409)
            resident = Resident.find_by_phone(phone)
            if resident is not None:
                return _err("This number is already on the Residents list. Contact the barangay office to verify your account.", 409)
            resident = Resident.objects.create(
                full_name=name, phone_number=phone, address=_clean(b.get("address"), 250),
                receives_sms=False)
            account = AppAccount.objects.create(
                resident=resident, username=username, password_hash=make_password(password),
                emergency_contact=_clean(b.get("emergencyContact"), 30))
    except IntegrityError:
        return _err("username or phone number already registered", 409)
    record(None, "app-register", f"account={account.pk}")
    return JsonResponse({"token": _issue_token(account), "user": _user(account)}, status=201)


@api(("POST",))
def login(request):
    ident = _clean(request.json.get("username"), 40).lower()
    password = str(request.json.get("password") or "")[:128]
    if _throttled("login-ip", _client_ip(request), 60, 900) or _throttled("login-user", ident, 10, 900):
        return _err("Too many attempts. Wait 15 minutes and try again.", 429)
    phone = sos_rules.normalize_phone(ident)
    account = AppAccount.objects.select_related("resident").filter(
        Q(username=ident) | (Q(resident__phone_hash=phone_index(phone)) if phone else Q(pk__isnull=True))).first()
    if not _DUMMY_HASH:
        _DUMMY_HASH.append(make_password("not-a-real-password"))
    good = check_password(password, account.password_hash if account else _DUMMY_HASH[0])
    if account is None or not good:
        return _err("Wrong username or password", 401)
    if not account.is_active:
        return _err("This account has been blocked. Contact the barangay office.", 403)
    return JsonResponse({"token": _issue_token(account), "user": _user(account)})


@api(("POST",))
@needs_login
def logout(request):
    request.token.delete()
    return JsonResponse({"ok": True})


@api(("GET",))
@needs_login
def me(request):
    active = sos_rules.active_for(request.account)
    return JsonResponse({"user": _user(request.account),
                         "activeSos": sos_rules.serialize(active) if active else None})


def _serialize_message(message):
    return {
        "id": message.pk,
        "sender": message.sender,
        "body": message.body,
        "createdAt": sos_rules.iso(message.created_at),
    }


@api(("GET", "POST"))
@needs_login
def resident_messages(request):
    conversation = ResidentConversation.objects.filter(account=request.account).first()
    if request.method == "GET":
        if conversation is None:
            return JsonResponse({"messages": []})
        conversation.messages.filter(
            sender=ResidentMessage.Sender.STAFF, read_by_resident=False,
        ).update(read_by_resident=True)
        messages = list(conversation.messages.order_by("-created_at", "-pk")[:100])
        messages.reverse()
        return JsonResponse({"messages": [_serialize_message(item) for item in messages]})

    raw_body = request.json.get("body")
    if not isinstance(raw_body, str):
        return _err("Message text is required.", 400)
    body = raw_body.strip()
    if not body or len(body) > 1000:
        return _err("Messages must contain 1 to 1000 characters.", 400)
    if (_throttled("message-account", request.account.pk, 30, 3600)
            or _throttled("message-ip", _client_ip(request), 60, 3600)):
        return _err("Too many messages. Please try again later.", 429)

    conversation, _ = ResidentConversation.objects.get_or_create(account=request.account)
    now = timezone.now()
    message = ResidentMessage.objects.create(
        conversation=conversation, sender=ResidentMessage.Sender.RESIDENT,
        body=body, read_by_resident=True, read_by_staff=False,
        created_at=now,
    )
    conversation.updated_at = now
    conversation.save(update_fields=["updated_at"])
    record(None, "app-message-sent", f"account={request.account.pk}")
    return JsonResponse({"message": _serialize_message(message)}, status=201)


@api(("POST",))
@needs_login
def sos_create(request):
    b = request.json
    if not request.account.is_verified:
        return _err("Your account must be verified by barangay staff before sending an SOS. Call 911 if this is urgent.", 403)
    kind = _clean(b.get("kind"), 40)
    note = _clean(b.get("note"), 300)
    if kind not in SOS_KINDS:
        return _err("Choose a valid emergency type.", 400)
    if kind == "Other" and not note:
        return _err("Describe the emergency before sending an SOS.", 400)
    lat, lng = _number(b.get("lat")), _number(b.get("lng"))
    if lat is None or lng is None or abs(lat) > 90 or abs(lng) > 180:
        return _err("valid lat and lng required", 400)
    accuracy = _number(b.get("accuracy"))
    existing = sos_rules.active_for(request.account)
    if existing is not None:
        sos_rules.update_location(existing, lat, lng, accuracy)
        existing.refresh_from_db()
        return JsonResponse(sos_rules.serialize(existing))
    if _throttled("sos-ip", _client_ip(request), 30, 3600):
        return _err("Too many help requests from this connection. Call 911 if you need urgent help.", 429)
    if _throttled("sos", request.account.pk, 3, 3600):
        return _err("Too many help requests. Call the barangay hotline.", 429)
    now = sos_rules.iso(timezone.now())
    account = request.account
    sos = SosRequest.objects.create(
        account=account, name=account.resident.full_name, phone=account.resident.phone_number,
        emergency_contact=account.emergency_contact, address=account.resident.address,
        kind=kind, note=note,
        latitude=lat, longitude=lng, accuracy_m=accuracy,
        location_source=_clean(b.get("locationSource"), 12) or "gps",
        history=[{"status": "sent", "ts": now, "by": "resident"}])
    record(None, "app-sos-sent", f"sos={sos.pk}")
    return JsonResponse(sos_rules.serialize(sos), status=201)


@api(("POST",))
@needs_login
def sos_action(request, pk, action):
    sos = SosRequest.objects.filter(pk=pk, account=request.account).first()
    if sos is None:
        return _err("not found", 404)
    if action == "location":
        lat, lng = _number(request.json.get("lat")), _number(request.json.get("lng"))
        if lat is None or lng is None or abs(lat) > 90 or abs(lng) > 180:
            return _err("valid lat and lng required", 400)
        sos_rules.update_location(sos, lat, lng, _number(request.json.get("accuracy")))
    else:
        sos_rules.set_status(sos, "cancelled" if action == "cancel" else "resolved", "resident")
    sos.refresh_from_db()
    return JsonResponse(sos_rules.serialize(sos))
