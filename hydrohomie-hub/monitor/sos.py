"""Help-request (SOS) rules shared by the resident app API and the dispatcher pages."""
import re
from datetime import timezone as dt_timezone

from django.utils import timezone

from .models import SosRequest

TERMINAL = ("resolved", "cancelled")
# Statuses a dispatcher may set. "cancelled" belongs to the resident.
DISPATCHER_STATUSES = ("received", "dispatched", "arrived", "resolved")


def iso(value):
    return value.astimezone(dt_timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def serialize(sos):
    """The shape the resident app expects."""
    return {
        "id": str(sos.pk),
        "userId": str(sos.account_id) if sos.account_id else None,
        "name": sos.name,
        "phone": sos.phone,
        "emergencyContact": sos.emergency_contact,
        "address": sos.address,
        "kind": sos.kind,
        "note": sos.note,
        "lat": sos.latitude,
        "lng": sos.longitude,
        "accuracy": sos.accuracy_m,
        "locationSource": sos.location_source,
        "status": sos.status,
        "createdAt": iso(sos.created_at),
        "updatedAt": iso(sos.updated_at),
        "history": sos.history,
    }


def set_status(sos, status, by):
    """Move a request to a new status. Returns False if it is already finished or unchanged."""
    if sos.status in TERMINAL or sos.status == status:
        return False
    now = timezone.now()
    sos.status = status
    sos.updated_at = now
    sos.history = list(sos.history) + [{"status": status, "ts": iso(now), "by": by}]
    sos.save(update_fields=["status", "updated_at", "history"])
    return True


def update_location(sos, lat, lng, accuracy=None):
    if sos.status in TERMINAL:
        return False
    sos.latitude, sos.longitude = lat, lng
    if accuracy is not None:
        sos.accuracy_m = accuracy
    sos.updated_at = timezone.now()
    sos.save(update_fields=["latitude", "longitude", "accuracy_m", "updated_at"])
    return True


def normalize_phone(raw):
    """Philippine mobile numbers to +639XXXXXXXXX. Returns None when it does not look right."""
    digits = re.sub(r"[\s\-().]", "", str(raw or ""))
    if re.fullmatch(r"\+639\d{9}", digits):
        return digits
    if re.fullmatch(r"09\d{9}", digits):
        return "+63" + digits[1:]
    if re.fullmatch(r"639\d{9}", digits):
        return "+" + digits
    if re.fullmatch(r"9\d{9}", digits):
        return "+63" + digits
    return None


def active_for(account):
    return SosRequest.objects.filter(account=account, status__in=SosRequest.ACTIVE).first()
