"""Change the key that encrypts residents' data.

1. Make a backup first (python manage.py backup_data).
2. Put the NEW key in .env as FIELD_ENCRYPTION_KEY and the OLD key in FIELD_ENCRYPTION_OLD_KEYS.
3. Run this command. Afterwards the old key can be removed from .env.
New key:  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
"""
from django.core.management.base import BaseCommand
from django.db import transaction

from monitor.models import AppAccount, Resident, SMSLog, SosRequest

FIELDS = {
    Resident: ["full_name", "phone_number", "address", "phone_hash"],
    AppAccount: ["emergency_contact"],
    SosRequest: ["name", "phone", "emergency_contact", "address", "note", "latitude", "longitude"],
    SMSLog: ["phone_number"],
}


class Command(BaseCommand):
    help = "Re-encrypt all personal data with the current FIELD_ENCRYPTION_KEY."

    def handle(self, *args, **opts):
        total = 0
        with transaction.atomic():
            for model, fields in FIELDS.items():
                for row in model.objects.all().iterator():
                    row.save(update_fields=fields)   # Resident.save also rebuilds the phone index
                    total += 1
        self.stdout.write(self.style.SUCCESS(f"Re-encrypted {total} records."))
