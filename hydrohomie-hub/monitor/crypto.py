"""Encryption of personal data stored in the database.

Names, phone numbers, addresses and emergency locations are encrypted before they are written,
so a copied database file or backup is unreadable without the key (FIELD_ENCRYPTION_KEY in .env).
Fernet (AES-128-CBC + HMAC-SHA256) from the `cryptography` package; nothing home-made.

A "blind index" (HMAC of the phone number) lets the database enforce one account per phone number
and find a resident by number without storing the number in clear.
"""
import base64
import functools
import hashlib
import hmac
import logging

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings

from .phones import normalize_phone

logger = logging.getLogger(__name__)

PREFIX = "enc1:"
UNREADABLE = "[cannot decrypt]"


@functools.lru_cache(maxsize=8)
def _fernet(keys):
    return MultiFernet([Fernet(k.encode()) for k in keys])


def _keys():
    primary = settings.FIELD_ENCRYPTION_KEY
    old = tuple(k for k in getattr(settings, "FIELD_ENCRYPTION_OLD_KEYS", ()) if k)
    return (primary,) + old


def encrypt(text):
    """Text to 'enc1:<token>'. Empty text stays empty."""
    if text is None or text == "":
        return text
    return PREFIX + _fernet(_keys()).encrypt(str(text).encode("utf-8")).decode("ascii")


def is_encrypted(value):
    return isinstance(value, str) and value.startswith(PREFIX)


def decrypt(value):
    """Reads encrypted text. Text without the prefix is old, unencrypted data and is returned as is."""
    if value is None or not is_encrypted(value):
        return value
    try:
        return _fernet(_keys()).decrypt(value[len(PREFIX):].encode("ascii")).decode("utf-8")
    except InvalidToken:
        logger.error("A value could not be decrypted. Is FIELD_ENCRYPTION_KEY the key it was saved with?")
        return UNREADABLE


def _index_key():
    raw = base64.urlsafe_b64decode(settings.FIELD_ENCRYPTION_KEY.encode())
    return hmac.new(raw, b"hydrohomie-blind-index-v1", hashlib.sha256).digest()


def blind_index(value):
    return hmac.new(_index_key(), str(value).encode("utf-8"), hashlib.sha256).hexdigest()


def phone_index(phone):
    """Same index for 0917 123 4567, 09171234567 and +639171234567."""
    text = str(phone or "")
    normal = normalize_phone(text)
    if normal is None:
        normal = "".join(ch for ch in text if ch.isdigit() or ch == "+")
    return blind_index("phone:" + normal)


def new_key():
    return Fernet.generate_key().decode("ascii")
