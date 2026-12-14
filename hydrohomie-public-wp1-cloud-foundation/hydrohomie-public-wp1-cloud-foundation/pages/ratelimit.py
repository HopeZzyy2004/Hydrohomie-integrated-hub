"""Rate limits stored in the database so every web worker shares the same counts."""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from .models import RateLimitBucket


def _key(name, ident):
    return f"{name}:{ident}"[:120]


def hit(name, ident, limit, window_seconds):
    """Count one use. Return True if it is allowed, False once the limit is reached."""
    now = timezone.now()
    with transaction.atomic():
        bucket, _ = RateLimitBucket.objects.select_for_update().get_or_create(
            key=_key(name, ident), defaults={"window_start": now, "count": 0})
        if now - bucket.window_start >= timedelta(seconds=window_seconds):
            bucket.window_start = now
            bucket.count = 0
        if bucket.count >= limit:
            return False
        bucket.count += 1
        bucket.save(update_fields=["window_start", "count"])
        return True


def blocked(name, ident, limit, window_seconds):
    """Read-only check used together with record() to count failures only."""
    now = timezone.now()
    bucket = RateLimitBucket.objects.filter(key=_key(name, ident)).first()
    if bucket is None or now - bucket.window_start >= timedelta(seconds=window_seconds):
        return False
    return bucket.count >= limit


def record(name, ident, window_seconds):
    """Count one failure without checking the limit."""
    now = timezone.now()
    with transaction.atomic():
        bucket, _ = RateLimitBucket.objects.select_for_update().get_or_create(
            key=_key(name, ident), defaults={"window_start": now, "count": 0})
        if now - bucket.window_start >= timedelta(seconds=window_seconds):
            bucket.window_start = now
            bucket.count = 0
        bucket.count += 1
        bucket.save(update_fields=["window_start", "count"])
