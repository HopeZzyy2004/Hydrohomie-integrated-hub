import logging
import threading
from datetime import timedelta

from django.conf import settings
from django.db import connection
from django.db.models import Q
from django.utils import timezone

from .models import Alert, AlertThreshold, Resident, SMSLog
from .phones import mask_phone

logger = logging.getLogger(__name__)

# Seconds to wait for Twilio before giving up on one message.
SMS_TIMEOUT_SECONDS = 15


def provider():
    return getattr(settings, "SMS_PROVIDER", "twilio")


def sms_config_problem():
    """Return a short text describing what is missing, or None if all is set."""
    if not settings.SMS_ENABLED:
        return "SMS is turned off (SMS_ENABLED is not True in .env)."
    if provider() == "semaphore":
        if not settings.SEMAPHORE_API_KEY:
            return "SEMAPHORE_API_KEY is missing in .env."
        return None
    if provider() == "iprog":
        if not settings.IPROG_API_TOKEN:
            return "IPROG_API_TOKEN is missing in .env."
        return None
    if provider() != "twilio":
        return f"Unknown SMS_PROVIDER '{provider()}'. Use iprog, semaphore or twilio."
    if not settings.TWILIO_ACCOUNT_SID or not settings.TWILIO_AUTH_TOKEN:
        return "TWILIO_ACCOUNT_SID or TWILIO_AUTH_TOKEN is missing in .env."
    if not settings.TWILIO_MESSAGING_SERVICE_SID and not settings.TWILIO_FROM:
        return "Set TWILIO_FROM or TWILIO_MESSAGING_SERVICE_SID in .env."
    return None


def _make_client():
    # Imported here so the project still starts if twilio is not installed.
    from twilio.http.http_client import TwilioHttpClient
    from twilio.rest import Client

    return Client(
        settings.TWILIO_ACCOUNT_SID,
        settings.TWILIO_AUTH_TOKEN,
        http_client=TwilioHttpClient(timeout=SMS_TIMEOUT_SECONDS),
    )


SEMAPHORE_URL = "https://api.semaphore.co/api/v4/messages"
SEMAPHORE_PRIORITY_URL = "https://api.semaphore.co/api/v4/priority"


def _semaphore_post(fields):
    """POST to Semaphore and return the parsed JSON. Separate so tests can replace it."""
    import json
    import urllib.error
    import urllib.parse
    import urllib.request

    url = SEMAPHORE_PRIORITY_URL if settings.SEMAPHORE_PRIORITY else SEMAPHORE_URL
    request = urllib.request.Request(
        url, data=urllib.parse.urlencode(fields).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "HydroHomie-Hub/1"})
    try:
        with urllib.request.urlopen(request, timeout=SMS_TIMEOUT_SECONDS) as response:  # nosec B310 - fixed https URL
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read(300).decode("utf-8", "ignore")
        raise RuntimeError(f"Semaphore answered HTTP {exc.code}: {detail}") from None


def _send_semaphore(phone_number, body):
    """Returns (message_id, error). Semaphore silently drops texts that start with 'TEST'."""
    text = body
    if text.strip().upper().startswith("TEST"):
        text = "HydroHomie: " + text
    fields = {"apikey": settings.SEMAPHORE_API_KEY, "number": phone_number.lstrip("+"), "message": text}
    if settings.SEMAPHORE_SENDER_NAME:
        fields["sendername"] = settings.SEMAPHORE_SENDER_NAME
    result = _semaphore_post(fields)
    if isinstance(result, list) and result and isinstance(result[0], dict):
        item = result[0]
        status = str(item.get("status", "")).lower()
        if status in ("failed", "refunded"):
            return str(item.get("message_id", "")), f"Semaphore status: {item.get('status')}"
        return str(item.get("message_id", "")), ""
    return "", f"Semaphore refused the message: {str(result)[:300]}"


IPROG_URL = "https://sms.iprogtech.com/api/v1/sms_messages"


def _iprog_post(payload):
    """POST JSON to iProg SMS and return the parsed reply. Separate so tests can replace it."""
    import json
    import urllib.error
    import urllib.request

    request = urllib.request.Request(
        IPROG_URL, data=json.dumps(payload).encode("utf-8"), method="POST",
        headers={"Content-Type": "application/json", "User-Agent": "HydroHomie-Hub/1"})
    try:
        with urllib.request.urlopen(request, timeout=SMS_TIMEOUT_SECONDS) as response:  # nosec B310 - fixed https URL
            raw = response.read().decode("utf-8", "ignore")
    except urllib.error.HTTPError as exc:
        detail = exc.read(300).decode("utf-8", "ignore")
        raise RuntimeError(f"iProg SMS answered HTTP {exc.code}: {detail}") from None
    try:
        return json.loads(raw)
    except ValueError:
        return {"raw": raw[:300]}


def _send_iprog(phone_number, body):
    """Returns (message_id, error). Never puts the API token in an error message."""
    result = _iprog_post({"api_token": settings.IPROG_API_TOKEN,
                          "phone_number": phone_number.lstrip("+"), "message": body})
    if isinstance(result, dict):
        status = str(result.get("status", "")).lower()
        if result.get("error") or status in ("error", "failed", "fail") or result.get("success") is False:
            return "", ("iProg SMS refused the message: " + str(result)[:300]).replace(settings.IPROG_API_TOKEN, "***")
        data = result.get("data") if isinstance(result.get("data"), dict) else result
        return str(data.get("message_id") or data.get("id") or ""), ""
    return "", ("iProg SMS gave an unexpected answer: " + str(result)[:300]).replace(settings.IPROG_API_TOKEN, "***")


def send_sms(phone_number, body, resident=None, alert=None):
    """Send one SMS and ALWAYS write one SMSLog row. Never raises.

    The log row is saved first as QUEUED, then updated to SENT or FAILED.
    SENT means Twilio accepted the message. It does not prove the phone got it,
    because delivery reports need a public webhook URL (see the A8 notes).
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

    if provider() in ("semaphore", "iprog"):
        send = _send_iprog if provider() == "iprog" else _send_semaphore
        try:
            message_id, error = send(phone_number, body)
        except Exception as exc:  # network errors, bad key, bad JSON
            logger.exception("SMS to %s failed", mask_phone(phone_number))
            message_id, error = "", str(exc)[:500]
        log.provider_sid = message_id[:64]
        log.status = SMSLog.Status.FAILED if error else SMSLog.Status.SENT
        log.error_message = error[:500]
        log.save(update_fields=["provider_sid", "status", "error_message"])
        return log

    try:
        client = _make_client()
        options = {"to": phone_number, "body": body}
        if settings.TWILIO_MESSAGING_SERVICE_SID:
            options["messaging_service_sid"] = settings.TWILIO_MESSAGING_SERVICE_SID
        else:
            options["from_"] = settings.TWILIO_FROM
        message = client.messages.create(**options)
    except Exception as exc:  # Twilio errors, network errors, bad settings
        logger.exception("SMS to %s failed", mask_phone(phone_number))
        log.status = SMSLog.Status.FAILED
        log.error_message = str(exc)[:500]
        log.save(update_fields=["status", "error_message"])
        return log

    log.provider_sid = message.sid or ""
    if message.status in ("failed", "undelivered"):
        log.status = SMSLog.Status.FAILED
        log.error_message = f"Twilio status: {message.status}"
    else:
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


SMS_MAX_CHARS = 320


def build_announcement_message(announcement):
    return f"HydroHomie: {announcement.title.strip()}. {announcement.body.strip()}"


def announcement_recipients():
    return Resident.objects.filter(receives_sms=True)


def notify_announcement(announcement):
    """Text every opted-in resident. Returns the log rows."""
    body = build_announcement_message(announcement)
    return [send_sms(r.phone_number, body, resident=r) for r in announcement_recipients()]


def dispatch_announcement_sms(announcement):
    """Start sending without blocking the page. Returns how many residents will be texted."""
    count = announcement_recipients().count()
    if count == 0:
        return 0
    if not settings.SMS_ASYNC:
        notify_announcement(announcement)
        return count

    announcement_id = announcement.pk

    def run():
        try:
            from .models import Announcement
            notify_announcement(Announcement.objects.get(pk=announcement_id))
        except Exception:
            logger.exception("Announcement SMS job failed for %s", announcement_id)
        finally:
            connection.close()

    threading.Thread(target=run, name="announcement-sms", daemon=True).start()
    return count
