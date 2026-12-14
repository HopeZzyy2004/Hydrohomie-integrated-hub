import json
import logging
import os
import re
import threading
import urllib.error
import urllib.request
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.db.models import Q
from django.utils import timezone

from .models import Alert, AlertThreshold, Resident, SMSLog

logger = logging.getLogger(__name__)

IPROG_URL = "https://www.iprogsms.com/api/v1/sms_messages"

# Seconds to wait for IPROG SMS before giving up on one message.
SMS_TIMEOUT_SECONDS = 15

# Markers kept in SMSLog.provider_sid while the GSM backup handles a message.
# The row stays QUEUED until the GSM module reports a result.
GSM_WAIT = "gsm:wait"   # online SMS failed, waiting for the GSM backup
GSM_BUSY = "gsm:busy"   # handed to the hub board, waiting for its answer
GSM_DONE = "gsm"        # sent by the GSM backup


def gsm_backup_enabled():
    """True when failed online messages should be handed to the GSM module on the hub."""
    value = getattr(settings, "GSM_BACKUP_ENABLED", None)
    if value is None:
        value = os.getenv("GSM_BACKUP_ENABLED", "False").strip().lower() == "true"
    return bool(value)


def sms_config_problem():
    """Return a short text describing what is missing, or None if all is set."""
    if not settings.SMS_ENABLED:
        return "SMS is turned off (SMS_ENABLED is not True in .env)."
    if not settings.IPROG_API_TOKEN:
        return "IPROG_API_TOKEN is missing in .env."
    return None


def normalize_phone(number):
    """+639171234567 or 09171234567 -> 639171234567. Philippine mobiles only."""
    digits = re.sub(r"\D", "", number or "")
    if digits.startswith("0") and len(digits) == 11:
        digits = "63" + digits[1:]
    if not (digits.startswith("639") and len(digits) == 12):
        raise ValueError("IPROG SMS only supports Philippine mobile numbers.")
    return digits


def _post(payload):
    """POST the JSON payload to IPROG SMS and return the decoded JSON reply.

    The token travels in the request body, not the URL, so it does not end up
    in proxy or access logs. Uses only the standard library.
    """
    request = urllib.request.Request(
        IPROG_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Accept": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=SMS_TIMEOUT_SECONDS) as response:
            raw = response.read()
    except urllib.error.HTTPError as exc:
        raw = exc.read()  # IPROG puts the reason in the body
    try:
        return json.loads(raw.decode("utf-8"))
    except ValueError:
        raise RuntimeError("IPROG SMS returned an unreadable reply.") from None


def _is_ok(reply):
    return str(reply.get("status")) in ("200", "success")


def send_sms(phone_number, body, resident=None, alert=None):
    """Send one SMS and ALWAYS write one SMSLog row. Never raises.

    The log row is saved first as QUEUED, then updated to SENT or FAILED.
    SENT means IPROG SMS accepted the message into its queue. It does not
    prove the phone received it.

    If the online service fails and the GSM backup is switched on, the row
    stays QUEUED with the marker GSM_WAIT. The serial bridge then sends it
    through the GSM module on the hub board and finishes the row.
    """
    log = SMSLog.objects.create(
        direction=SMSLog.Direction.OUTBOUND,
        phone_number=phone_number,
        body=body,
        status=SMSLog.Status.QUEUED,
        resident=resident,
        alert=alert,
    )

    problem = sms_config_problem()
    if problem:
        log.status = SMSLog.Status.FAILED
        log.error_message = problem
        log.save(update_fields=["status", "error_message"])
        return log

    try:
        payload = {
            "api_token": settings.IPROG_API_TOKEN,
            "phone_number": normalize_phone(phone_number),
            "message": body,
        }
        provider = getattr(settings, "IPROG_SMS_PROVIDER", None)
        if provider in (0, 1, 2):
            payload["sms_provider"] = provider
        reply = _post(payload)
        if not _is_ok(reply):
            raise RuntimeError(str(reply.get("message") or "IPROG SMS refused the message.")[:300])
    except Exception as exc:  # bad number, network error, API refusal
        # Log the error type only: never the payload, which holds the token.
        logger.error("SMS to %s failed: %s", phone_number, type(exc).__name__)
        # A number the online service cannot use would fail on GSM too.
        if gsm_backup_enabled() and not isinstance(exc, ValueError):
            log.provider_sid = GSM_WAIT
            log.error_message = f"Online SMS failed ({str(exc)[:200]}). Waiting for the GSM backup."
            log.save(update_fields=["provider_sid", "error_message"])
            return log
        log.status = SMSLog.Status.FAILED
        log.error_message = str(exc)[:500]
        log.save(update_fields=["status", "error_message"])
        return log

    log.provider_sid = str(reply.get("message_id") or "")[:100]
    log.status = SMSLog.Status.SENT
    log.save(update_fields=["provider_sid", "status", "error_message"])
    return log


def build_alert_message(alert):
    """Plain fixed text. No URLs and no phone numbers (Philippine SMS rules)."""
    place = alert.node.location or alert.node.name or alert.node.node_id
    return (
        f"HydroHomie flood alert: water level is high near {place}. "
        "Move to higher ground and follow barangay instructions."
    )


def alert_recipients(alert):
    """Residents who opted in. A resident with no zone gets alerts from all zones."""
    return Resident.objects.filter(receives_sms=True).filter(
        Q(node=alert.node) | Q(node__isnull=True)
    )


def in_cooldown(alert):
    """True if an alert SMS for this node was already sent within the cooldown."""
    threshold = AlertThreshold.objects.filter(node=alert.node, is_active=True).first()
    minutes = threshold.cooldown_minutes if threshold else 0
    if minutes <= 0:
        return False
    since = timezone.now() - timedelta(minutes=minutes)
    return (
        SMSLog.objects.filter(alert__node=alert.node, created_at__gte=since)
        .exclude(alert=alert)
        .exclude(status=SMSLog.Status.FAILED)
        .exists()
    )


def notify_alert(alert):
    """Text every opted-in resident of the alert's zone. Returns the log rows."""
    if in_cooldown(alert):
        logger.info("Alert SMS for %s skipped: cooldown is active.", alert.node.node_id)
        return []
    body = build_alert_message(alert)
    return [
        send_sms(resident.phone_number, body, resident=resident, alert=alert)
        for resident in alert_recipients(alert)
    ]


def dispatch_alert_sms(alert):
    """Start sending without blocking the caller."""
    if not alert_recipients(alert).exists():
        return
    if not settings.SMS_ASYNC:
        notify_alert(alert)
        return

    alert_id = alert.pk

    def run():
        try:
            fresh = Alert.objects.select_related("node").get(pk=alert_id)
            notify_alert(fresh)
        except Exception:
            logger.exception("Alert SMS job failed for alert %s", alert_id)
        finally:
            connection.close()

    threading.Thread(target=run, name="alert-sms", daemon=True).start()
