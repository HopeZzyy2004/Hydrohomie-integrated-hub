import logging

from django.conf import settings
from dotenv import dotenv_values, set_key

logger = logging.getLogger(__name__)

FIELDS = {
    "sms_enabled": ("SMS_ENABLED", "bool"),
    "sms_provider": ("SMS_PROVIDER", "text"),
    "semaphore_api_key": ("SEMAPHORE_API_KEY", "secret"),
    "semaphore_sender_name": ("SEMAPHORE_SENDER_NAME", "text"),
    "twilio_account_sid": ("TWILIO_ACCOUNT_SID", "text"),
    "twilio_auth_token": ("TWILIO_AUTH_TOKEN", "secret"),
    "twilio_from": ("TWILIO_FROM", "text"),
    "public_publish_enabled": ("PUBLIC_PUBLISH_ENABLED", "bool"),
    "public_site_url": ("PUBLIC_SITE_URL", "text"),
    "public_site_token": ("PUBLIC_SITE_TOKEN", "secret"),
    "public_publish_interval": ("PUBLIC_PUBLISH_INTERVAL", "text"),
    "serial_port": ("SERIAL_PORT", "text"),
}


def env_path():
    return settings.DATA_DIR / ".env"


def initial():
    values = dotenv_values(env_path())
    out = {}
    for field, (key, kind) in FIELDS.items():
        raw = values.get(key) or ""
        if kind == "secret":
            continue
        out[field] = raw.strip().lower() == "true" if kind == "bool" else raw
    return out


def secrets_set():
    values = dotenv_values(env_path())
    return {f: bool(values.get(k)) for f, (k, kind) in FIELDS.items() if kind == "secret"}


def save(cleaned, user):
    path = env_path()
    path.touch(exist_ok=True)
    current = dotenv_values(path)
    changed = []
    for field, (key, kind) in FIELDS.items():
        value = cleaned.get(field)
        if kind == "secret":
            if not value:
                continue
            new = value
        elif kind == "bool":
            new = "True" if value else "False"
        else:
            new = "" if value is None else str(value)
        if (current.get(key) or "") != new:
            set_key(str(path), key, new, quote_mode="always")
            changed.append(key)
    if changed:
        logger.info("Settings changed by %s: %s", user, ", ".join(changed))
    return changed