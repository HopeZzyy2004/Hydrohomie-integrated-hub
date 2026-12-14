from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from pages.models import AuditLog, EnrollmentCode, RateLimitBucket


class Command(BaseCommand):
    help = "Delete old rate-limit counters, spent or expired enrollment codes and old audit entries."

    def add_arguments(self, parser):
        parser.add_argument("--audit-days", type=int, default=365)

    def handle(self, *args, **opts):
        now = timezone.now()
        buckets = RateLimitBucket.objects.filter(window_start__lt=now - timedelta(days=1)).delete()[0]
        codes = EnrollmentCode.objects.filter(expires_at__lt=now - timedelta(days=7)).delete()[0]
        logs = AuditLog.objects.filter(
            created_at__lt=now - timedelta(days=opts["audit_days"])).delete()[0]
        self.stdout.write(f"Removed {buckets} counters, {codes} codes, {logs} audit entries.")
