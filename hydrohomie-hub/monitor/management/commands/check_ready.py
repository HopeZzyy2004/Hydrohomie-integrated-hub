"""Is this installation ready to be tested with real residents?  python manage.py check_ready"""
import os
import re

from django.conf import settings
from django.core.management.base import BaseCommand

from monitor.crypto import UNREADABLE, decrypt, encrypt, is_encrypted
from monitor.models import (
    AlertThreshold, AppAccount, EvacuationCenter, Resident, SensorNode, SMSLog, SosRequest,
)
from monitor.sms import sms_config_problem


class Command(BaseCommand):
    help = "Check the settings and data that matter before real residents use the app."

    def handle(self, *args, **opts):
        self.bad = 0
        self.warn = 0

        self.section("Security")
        self.report(not settings.DEBUG, "DEBUG is off", "DEBUG is on. Set DEBUG=False (or remove it) in .env.", fail=True)
        self.report(len(settings.SECRET_KEY) >= 32, "SECRET_KEY is long enough", "SECRET_KEY is too short.", fail=True)
        self.report(encrypt("x") != "x" and decrypt(encrypt("check")) == "check",
                   "Personal data encryption works", "Encryption self-test failed.", fail=True)
        env_key = bool(os.getenv("FIELD_ENCRYPTION_KEY"))
        self.report(env_key, "FIELD_ENCRYPTION_KEY is set in .env",
                   "FIELD_ENCRYPTION_KEY is not in .env.")
        self.stdout.write("   Keep a copy of the .env file somewhere safe, apart from the database and backups.")
        hosts = settings.ALLOWED_HOSTS
        self.report("*" not in hosts, "ALLOWED_HOSTS does not allow every host",
                   "ALLOWED_HOSTS contains '*'. List your real host names.", fail=True)
        self.report(settings.HTTPS_ONLY, "HTTPS profile is on (HYDROHOMIE_HTTPS=1)",
                   "HTTPS profile is off. Fine on this PC; turn it on (HYDROHOMIE_HTTPS=1) when the hub itself "
                   "is served over HTTPS to the internet.")

        self.section("Stored personal data")
        plain = unreadable = 0
        # Look at the raw database values, not the decrypted ones.
        from django.db import connection
        for table, columns in (("monitor_resident", ("full_name", "phone_number", "address")),
                               ("monitor_appaccount", ("emergency_contact",)),
                               ("monitor_sosrequest", ("name", "phone", "emergency_contact", "address", "note")),
                               ("monitor_smslog", ("phone_number",))):
            with connection.cursor() as cursor:
                cursor.execute(f"SELECT {', '.join(columns)} FROM {table}")
                for row in cursor.fetchall():
                    for value in row:
                        if value:
                            if not is_encrypted(value):
                                plain += 1
                            elif decrypt(value) == UNREADABLE:
                                unreadable += 1
        self.report(plain == 0, "All personal data in the database is encrypted",
                   f"{plain} personal value(s) are not encrypted. Run: python manage.py rotate_encryption_key", fail=True)
        self.report(unreadable == 0, "All encrypted data can be read with the current key",
                   f"{unreadable} value(s) cannot be decrypted. FIELD_ENCRYPTION_KEY is not the key they were saved with.",
                   fail=True)

        self.section("SMS")
        problem = sms_config_problem()
        self.report(problem is None, f"SMS is ready ({settings.SMS_PROVIDER})", problem or "")
        if problem is None:
            self.stdout.write("   Test it:  python manage.py send_test_sms +639XXXXXXXXX")

        self.section("Map and residents")
        located = SensorNode.objects.filter(is_active=True, latitude__isnull=False, longitude__isnull=False).count()
        self.report(located > 0, f"{located} sensor zone(s) shown on the app map",
                   "No sensor zone has a latitude and longitude yet (Nodes page). The app map will show no zones.")
        self.report(EvacuationCenter.objects.exists(), f"{EvacuationCenter.objects.count()} evacuation center(s)",
                   "No evacuation centers yet (Evac centers page).")
        self.report(AlertThreshold.objects.filter(is_active=True).exists(), "Alert thresholds are set",
                   "No alert threshold yet (Thresholds page). Sensors cannot raise alerts without one.")
        self.stdout.write(f"   Residents: {Resident.objects.count()}, app accounts: {AppAccount.objects.count()}")

        self.section("Hardware (when it is ready)")
        secret = os.getenv("LORA_SHARED_SECRET", "")
        self.report(bool(re.fullmatch(r"[A-Za-z0-9]{32,128}", secret)), "LORA_SHARED_SECRET is valid",
                   "LORA_SHARED_SECRET is missing or invalid (32-128 letters and digits). Needed to flash the boards.")

        self.stdout.write("")
        if self.bad:
            self.stdout.write(self.style.ERROR(f"{self.bad} problem(s) to fix before real residents use it."))
        else:
            self.stdout.write(self.style.SUCCESS("Ready for testing." + (f" {self.warn} thing(s) to review." if self.warn else "")))

    def section(self, title):
        self.stdout.write(self.style.MIGRATE_HEADING(f"\n{title}"))

    def report(self, ok, good, bad, fail=False):
        if ok:
            self.stdout.write(self.style.SUCCESS(f" [ok]   {good}"))
        elif fail:
            self.bad += 1
            self.stdout.write(self.style.ERROR(f" [FIX]  {bad}"))
        else:
            self.warn += 1
            self.stdout.write(self.style.WARNING(f" [todo] {bad}"))
