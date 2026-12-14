from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from monitor.backup import backup_sqlite


class Command(BaseCommand):
    help = "Back up the SQLite database into DATA_DIR/backups."

    def add_arguments(self, parser):
        parser.add_argument("--keep", type=int, default=14)

    def handle(self, *args, **options):
        if connection.vendor != "sqlite":
            raise CommandError("This command backs up SQLite only. Use pg_dump for PostgreSQL.")
        source = Path(settings.DATABASES["default"]["NAME"])
        target = backup_sqlite(source, Path(settings.DATA_DIR) / "backups", options["keep"])
        self.stdout.write(self.style.SUCCESS(f"Backup saved: {target}"))