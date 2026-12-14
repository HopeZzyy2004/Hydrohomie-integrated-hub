import hashlib
import hmac
import secrets
from datetime import timedelta

from django.db import IntegrityError, models, transaction
from django.utils import timezone


class ZoneStatus(models.Model):
    STATES = [("normal", "Normal"), ("watch", "Watch"), ("alert", "Alert"),
              ("offline", "Offline"), ("unknown", "Unknown")]
    key = models.SlugField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    state = models.CharField(max_length=10, choices=STATES, default="unknown")
    level_cm = models.FloatField(null=True, blank=True)
    measured_at = models.DateTimeField()
    received_at = models.DateTimeField(auto_now=True)
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    road_path = models.JSONField(default=list, blank=True)
    prev_level_cm = models.FloatField(null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.state})"


class PublicAlert(models.Model):
    SEVERITIES = [("watch", "Watch"), ("alert", "Alert")]
    external_id = models.CharField(max_length=64, unique=True)
    zone_key = models.SlugField(max_length=40)
    zone_name = models.CharField(max_length=80)
    severity = models.CharField(max_length=10, choices=SEVERITIES)
    started_at = models.DateTimeField()
    ended_at = models.DateTimeField(null=True, blank=True)
    summary = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.zone_name} {self.severity} {self.started_at:%Y-%m-%d %H:%M}"


class PublicAnnouncement(models.Model):
    LEVELS = [("info", "Information"), ("warning", "Warning"), ("danger", "Danger")]
    external_id = models.CharField(max_length=64, unique=True)
    title = models.CharField(max_length=120)
    body = models.TextField(max_length=2000)
    published_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)
    level = models.CharField(max_length=8, choices=LEVELS, default="info")

    class Meta:
        ordering = ["-published_at"]

    def __str__(self):
        return self.title


class EvacuationCenter(models.Model):
    external_id = models.CharField(max_length=64, unique=True)
    name = models.CharField(max_length=120)
    address = models.CharField(max_length=250, blank=True)
    latitude = models.FloatField()
    longitude = models.FloatField()
    capacity = models.PositiveIntegerField(default=100)
    occupied = models.PositiveIntegerField(default=0)
    is_open = models.BooleanField(default=True)
    contact_phone = models.CharField(max_length=30, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class HubHeartbeat(models.Model):
    last_seen = models.DateTimeField()
    hub_sent_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Last heard from the hub at {self.last_seen:%Y-%m-%d %H:%M:%S}"


def hash_secret(value):
    """SHA-256 of a high-entropy random secret. Never used for passwords."""
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


SCOPE_INGEST = "ingest"
SCOPE_SYNC = "sync"
SCOPE_STAFF_ADMIN = "staff_admin"


class DeviceToken(models.Model):
    """One hub laptop. The token itself is shown once and only its hash is stored."""

    name = models.CharField(max_length=80)
    prefix = models.CharField(max_length=12, unique=True, editable=False)
    secret_hash = models.CharField(max_length=64, editable=False)
    scopes = models.JSONField(default=list, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_used_at = models.DateTimeField(null=True, blank=True)
    last_ip = models.GenericIPAddressField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} ({self.prefix})"

    @classmethod
    def issue(cls, name, scopes):
        for _ in range(5):
            prefix = secrets.token_hex(4)
            secret = secrets.token_urlsafe(32)
            try:
                with transaction.atomic():
                    device = cls.objects.create(
                        name=name, prefix=prefix, secret_hash=hash_secret(secret),
                        scopes=list(scopes))
            except IntegrityError:
                continue
            return device, f"hh_{prefix}_{secret}"
        raise RuntimeError("Could not allocate a unique device prefix.")

    @staticmethod
    def parse(raw):
        parts = raw.split("_", 2)
        if len(parts) != 3 or parts[0] != "hh" or not parts[1] or not parts[2]:
            return None
        return parts[1], parts[2]

    def verify_secret(self, secret):
        return hmac.compare_digest(self.secret_hash, hash_secret(secret))

    def has_scope(self, scope):
        return scope in (self.scopes or [])

    def revoke(self):
        self.is_active = False
        self.revoked_at = timezone.now()
        self.save(update_fields=["is_active", "revoked_at"])


class EnrollmentCode(models.Model):
    """Single-use code that lets one new laptop obtain a device token."""

    ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    LENGTH = 12
    LIFETIME = timedelta(minutes=15)

    code_hash = models.CharField(max_length=64, unique=True, editable=False)
    note = models.CharField(max_length=120, blank=True)
    grants_staff_admin = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(editable=False)
    used_at = models.DateTimeField(null=True, blank=True, editable=False)
    device = models.ForeignKey(
        DeviceToken, null=True, blank=True, editable=False,
        on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.note or f"Enrollment code {self.created_at:%Y-%m-%d %H:%M}"

    @staticmethod
    def normalize(text):
        return "".join(ch for ch in str(text).upper() if ch.isalnum())

    def assign_new_code(self):
        raw = "".join(secrets.choice(self.ALPHABET) for _ in range(self.LENGTH))
        self.code_hash = hash_secret(raw)
        self.expires_at = timezone.now() + self.LIFETIME
        return f"{raw[:4]}-{raw[4:8]}-{raw[8:]}"

    @classmethod
    def issue(cls, note="", grants_staff_admin=False):
        row = cls(note=note, grants_staff_admin=grants_staff_admin)
        code = row.assign_new_code()
        row.save()
        return row, code


class AuditLog(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    actor = models.CharField(max_length=80)
    action = models.CharField(max_length=60)
    target = models.CharField(max_length=120, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    detail = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.created_at:%Y-%m-%d %H:%M:%S} {self.actor} {self.action}"


class RateLimitBucket(models.Model):
    key = models.CharField(max_length=120, unique=True)
    window_start = models.DateTimeField()
    count = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.key}: {self.count}"
