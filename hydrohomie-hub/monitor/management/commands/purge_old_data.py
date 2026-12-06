"""Delete personal records nobody needs any more (data minimisation).

  python manage.py purge_old_data --sos-days 365 --sms-days 180
Run it now and then, for example monthly. It never touches residents or accounts.
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from monitor.models import SMSLog, SosRequest


class Command(BaseCommand):
    help = "Delete finished help requests and SMS log rows older than the given number of days."

    def add_arguments(self, parser):
        parser.add_argument("--sos-days", type=int, default=365)
        parser.add_argument("--sms-days", type=int, default=180)
        parser.add_argument("--dry-run", action="store_true")

    def handle(self, *args, **opts):
        now = timezone.now()
        sos = SosRequest.objects.filter(created_at__lt=now - timedelta(days=opts["sos_days"]),
                                        status__in=("resolved", "cancelled"))
        sms = SMSLog.objects.filter(created_at__lt=now - timedelta(days=opts["sms_days"]))
        self.stdout.write(f"Finished help requests older than {opts['sos_days']} days: {sos.count()}")
        self.stdout.write(f"SMS log rows older than {opts['sms_days']} days: {sms.count()}")
        if opts["dry_run"]:
            self.stdout.write("Dry run: nothing deleted.")
            return
        sos.delete()
        sms.delete()
        self.stdout.write(self.style.SUCCESS("Done."))
