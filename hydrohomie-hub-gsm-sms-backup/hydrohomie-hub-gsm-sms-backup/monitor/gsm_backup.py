"""Outbox for the GSM backup.

When the online SMS service fails, send_sms() leaves the SMSLog row QUEUED with
provider_sid GSM_WAIT. The serial bridge, which is the only program that holds
the hub's USB port, picks those rows up here, sends them to the hub board as
one line, and finishes each row from the hub's answer.
"""
import re
import unicodedata
from datetime import timedelta

from django.utils import timezone

from .models import SMSLog
from .sms import GSM_BUSY, GSM_DONE, GSM_WAIT, gsm_backup_enabled, normalize_phone

MAX_AGE = timedelta(minutes=30)       # an alert text this old is no longer useful
REPLY_TIMEOUT_SECONDS = 90            # the hub waits up to 60 s for the network
MAX_TEXT = 160
RETRY_ERRORS = {"gsm_not_ready", "no_network"}

_SWAPS = {
    "\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
    "\u2013": "-", "\u2014": "-", "\u2026": "...", "\u00a0": " ",
}


def enabled():
    return gsm_backup_enabled()


def gsm_text(body):
    """Plain ASCII that the GSM alphabet carries in one piece, at most 160 characters."""
    text = "".join(_SWAPS.get(ch, ch) for ch in (body or ""))
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[\[\]{}\\^~|`]", " ", text)
    text = re.sub(r"[\r\n\t]+", " ", text)
    text = re.sub(r" {2,}", " ", text).strip()
    return text[:MAX_TEXT].strip()


def hub_line(log):
    """The bytes to write to the hub for one row, or None if it cannot be sent."""
    try:
        number = "+" + normalize_phone(log.phone_number)
    except ValueError:
        return None
    text = gsm_text(log.body)
    if not text:
        return None
    return f"SMS|{log.pk}|{number}|{text}\n".encode("ascii")


def _waiting():
    return SMSLog.objects.filter(status=SMSLog.Status.QUEUED, provider_sid=GSM_WAIT)


def next_waiting():
    return _waiting().order_by("created_at", "pk").first()


def _finish(log, status, message, provider_sid=""):
    log.status = status
    log.provider_sid = provider_sid
    log.error_message = message[:500]
    log.save(update_fields=["status", "provider_sid", "error_message"])


def mark_handed_over(log):
    log.provider_sid = GSM_BUSY
    log.save(update_fields=["provider_sid"])


def fail_bad_message(log):
    _finish(log, SMSLog.Status.FAILED, "The GSM backup cannot send this number or text.")


def fail_unknown(log_id):
    """No answer from the hub: it may or may not have been delivered, so never resend."""
    log = SMSLog.objects.filter(pk=log_id, provider_sid=GSM_BUSY).first()
    if log is not None:
        _finish(log, SMSLog.Status.FAILED,
                "No answer from the GSM backup. The message may have been delivered. It was not resent.")


def recover_after_restart():
    """Rows left with the hub when the bridge stopped: finish them, never resend."""
    for log in SMSLog.objects.filter(status=SMSLog.Status.QUEUED, provider_sid=GSM_BUSY):
        _finish(log, SMSLog.Status.FAILED,
                "The bridge stopped while the GSM backup was sending. "
                "The message may have been delivered. It was not resent.")


def expire_old(now=None):
    cutoff = (now or timezone.now()) - MAX_AGE
    for log in _waiting().filter(created_at__lt=cutoff):
        _finish(log, SMSLog.Status.FAILED,
                "The GSM backup could not send this within 30 minutes. " + log.error_message)


def apply_reply(reply):
    """Finish a row from the hub's answer. Returns "done", "retry", or None if it is not ours."""
    try:
        log_id = int(reply.get("id"))
    except (TypeError, ValueError):
        return None
    log = SMSLog.objects.filter(pk=log_id, status=SMSLog.Status.QUEUED, provider_sid=GSM_BUSY).first()
    if log is None:
        return None

    result = reply.get("sms")
    err = str(reply.get("err") or "")[:40]
    earlier = log.error_message

    if result == "sent":
        _finish(log, SMSLog.Status.SENT, "Sent by the GSM backup. " + earlier, GSM_DONE)
        return "done"
    if result == "busy" or (result == "failed" and err in RETRY_ERRORS):
        log.provider_sid = GSM_WAIT
        log.save(update_fields=["provider_sid"])
        return "retry"
    if result == "unknown":
        _finish(log, SMSLog.Status.FAILED,
                "No answer from the mobile network. The message may have been delivered. "
                "It was not resent. " + earlier)
        return "done"
    _finish(log, SMSLog.Status.FAILED, f"The GSM backup failed ({err or result}). " + earlier)
    return "done"
