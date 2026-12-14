import io
import json
from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.db.utils import NotSupportedError
from django.test import TestCase, TransactionTestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .crypto import UNREADABLE, decrypt, encrypt, is_encrypted, new_key, phone_index
from .forms import ResidentForm
from .models import AppAccount, AppToken, AuditLog, Resident, SMSLog, SosRequest
from .roles import ADMIN, OPERATOR, set_role

User = get_user_model()
PW = "Str0ng-pass-phrase-77"


def staff(name, role):
    user = User.objects.create_user(name, password=PW)
    set_role(user, role)
    return user


def api(client, path, data=None, token=None, method="post"):
    extra = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    if method == "get":
        return client.get("/api/app/" + path, **extra)
    return client.post("/api/app/" + path, json.dumps(data or {}), content_type="application/json", **extra)


def signup(client, username="juan", phone="0917 123 4567", name="Juan Dela Cruz", password="Resident-pass-123!"):
    r = api(client, "auth/register", {"name": name, "username": username, "phone": phone, "password": password,
                                      "address": "Purok 3, NHA Kauswagan", "emergencyContact": "09175550000"})
    return r, (r.json().get("token") if r.status_code == 201 else None)


def raw(table, column):
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT {column} FROM {table}")
        return [row[0] for row in cursor.fetchall()]


class EncryptionAtRestTests(TestCase):
    def setUp(self):
        cache.clear()
        _, self.token = signup(self.client)
        AppAccount.objects.update(is_verified=True)
        api(self.client, "sos", {
            "lat": 8.4962, "lng": 124.6396, "kind": "Need evacuation",
            "note": "Water at the door",
        }, self.token)
        SMSLog.objects.create(phone_number="+639171234567", body="HydroHomie alert", status="SENT")

    def test_names_numbers_addresses_are_not_readable_in_the_database_file(self):
        everything = ""
        for table, column in (("monitor_resident", "full_name"), ("monitor_resident", "phone_number"),
                              ("monitor_resident", "address"), ("monitor_appaccount", "emergency_contact"),
                              ("monitor_sosrequest", "name"), ("monitor_sosrequest", "phone"),
                              ("monitor_sosrequest", "address"), ("monitor_sosrequest", "note"),
                              ("monitor_sosrequest", "latitude"), ("monitor_sosrequest", "longitude"),
                              ("monitor_smslog", "phone_number")):
            values = raw(table, column)
            self.assertTrue(values and all(is_encrypted(v) for v in values), f"{table}.{column} not encrypted: {values}")
            everything += " ".join(values)
        for secret in ("Juan", "Dela Cruz", "917", "Purok", "Kauswagan", "5550000", "8.4962", "124.6396", "Water"):
            self.assertNotIn(secret, everything, secret)

    def test_the_app_and_admin_still_read_the_real_values(self):
        resident = Resident.objects.get()
        self.assertEqual((resident.full_name, resident.phone_number, resident.address),
                         ("Juan Dela Cruz", "+639171234567", "Purok 3, NHA Kauswagan"))
        sos = SosRequest.objects.get()
        self.assertEqual((sos.latitude, sos.longitude, sos.note, sos.phone), (8.4962, 124.6396, "Water at the door", "+639171234567"))
        self.client.force_login(staff("op", OPERATOR))
        self.assertEqual(self.client.get(reverse("sos-data")).json()["requests"][0]["lat"], 8.4962)
        html = self.client.get(reverse("residents")).content.decode()
        self.assertIn("Juan Dela Cruz", html)
        self.assertIn("Juan", self.client.get(reverse("residents"), {"q": "purok 3"}).content.decode())
        self.assertIn("Juan", self.client.get(reverse("residents"), {"q": "0917 123"}).content.decode())
        self.assertNotIn("Juan", self.client.get(reverse("residents"), {"q": "nobody"}).content.decode())

    def test_passwords_are_one_way_hashes(self):
        stored = AppAccount.objects.get().password_hash
        self.assertTrue(stored.startswith("pbkdf2_sha256$"))
        self.assertNotIn("Resident-pass-123!", stored)

    def test_tokens_are_stored_only_as_hashes(self):
        self.assertNotIn(self.token, " ".join(raw("monitor_apptoken", "key_hash")))

    def test_searching_an_encrypted_column_is_refused_instead_of_silently_failing(self):
        with self.assertRaises(NotSupportedError):
            list(Resident.objects.filter(phone_number="+639171234567"))
        with self.assertRaises(NotSupportedError):
            list(Resident.objects.filter(full_name__icontains="Juan"))

    def test_same_number_gives_the_same_blind_index_in_any_format(self):
        self.assertEqual(phone_index("0917 123 4567"), phone_index("+639171234567"))
        self.assertNotEqual(phone_index("0917 123 4568"), phone_index("+639171234567"))
        self.assertNotIn("917", Resident.objects.get().phone_hash)

    def test_every_encryption_uses_a_fresh_random_value(self):
        self.assertNotEqual(encrypt("same"), encrypt("same"))
        self.assertEqual(decrypt(encrypt("same")), "same")


class KeyHandlingTests(TestCase):
    def setUp(self):
        cache.clear()
        signup(self.client)

    def test_wrong_key_shows_a_placeholder_and_never_garbage_or_a_crash(self):
        with override_settings(FIELD_ENCRYPTION_KEY=new_key()):
            self.assertEqual(Resident.objects.get().full_name, UNREADABLE)

    def test_old_data_stays_readable_while_rotating_and_rotation_finishes_the_job(self):
        old = __import__("django.conf").conf.settings.FIELD_ENCRYPTION_KEY
        fresh = new_key()
        with override_settings(FIELD_ENCRYPTION_KEY=fresh, FIELD_ENCRYPTION_OLD_KEYS=(old,)):
            self.assertEqual(Resident.objects.get().full_name, "Juan Dela Cruz")
            call_command("rotate_encryption_key", stdout=StringIO())
        with override_settings(FIELD_ENCRYPTION_KEY=fresh, FIELD_ENCRYPTION_OLD_KEYS=()):
            self.assertEqual(Resident.objects.get().full_name, "Juan Dela Cruz")
            self.assertEqual(Resident.find_by_phone("0917 123 4567").pk, Resident.objects.get().pk)
        self.assertEqual(Resident.objects.get().full_name, UNREADABLE)  # back to the old key: no longer readable

    def test_old_unencrypted_rows_are_still_readable(self):
        with connection.cursor() as cursor:
            cursor.execute("UPDATE monitor_resident SET full_name = 'Plain Old Name'")
        self.assertEqual(Resident.objects.get().full_name, "Plain Old Name")

    def test_check_ready_reports_unencrypted_data_and_unreadable_data(self):
        out = StringIO()
        call_command("check_ready", stdout=out, skip_checks=False)
        self.assertIn("All personal data in the database is encrypted", out.getvalue())
        with connection.cursor() as cursor:
            cursor.execute("UPDATE monitor_resident SET address = 'plain address'")
        out = StringIO()
        call_command("check_ready", stdout=out)
        self.assertIn("not encrypted", out.getvalue())
        with override_settings(FIELD_ENCRYPTION_KEY=new_key()):
            out = StringIO()
            call_command("check_ready", stdout=out)
            self.assertIn("cannot be decrypted", out.getvalue())


class DuplicateAndFormTests(TestCase):
    def test_staff_cannot_add_a_second_resident_with_the_same_number(self):
        Resident.objects.create(full_name="A", phone_number="+639171234567")
        form = ResidentForm({"full_name": "B", "phone_number": "+639171234567", "address": "", "receives_sms": "on"})
        self.assertFalse(form.is_valid())
        self.assertIn("already exists", str(form.errors))

    def test_editing_a_resident_keeps_its_own_number(self):
        r = Resident.objects.create(full_name="A", phone_number="+639171234567")
        form = ResidentForm({"full_name": "A2", "phone_number": "+639171234567", "address": "", "receives_sms": "on"}, instance=r)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertEqual(Resident.find_by_phone("+639171234567").full_name, "A2")


class PasswordAndTokenTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_weak_passwords_are_refused(self):
        for weak in (
            "password", "12345678", "qwertyuiop", "short",
            "lettersOnly", "letters123", "12345678!", "letters!!",
        ):
            cache.clear()
            r, _ = signup(self.client, username=f"u{weak[:4]}", phone="0917 000 0001", password=weak)
            self.assertEqual(r.status_code, 400, weak)
        self.assertEqual(AppAccount.objects.count(), 0)
        cache.clear()
        self.assertEqual(signup(self.client, password="river-bank-7731!")[0].status_code, 201)

    def test_a_phone_unused_for_90_days_must_sign_in_again(self):
        _, token = signup(self.client)
        AppToken.objects.update(last_used=timezone.now() - timedelta(days=91))
        self.assertEqual(api(self.client, "me", token=token, method="get").status_code, 401)
        self.assertEqual(AppToken.objects.count(), 0)

    def test_admin_cannot_set_a_weak_resident_password(self):
        signup(self.client)
        account = AppAccount.objects.get()
        self.client.force_login(staff("boss", ADMIN))
        url = reverse("app-account-password", args=[account.pk])
        self.assertEqual(self.client.post(url, {"password": "12345678"}).status_code, 200)
        self.assertRedirects(self.client.post(url, {"password": "river-bank-7731!"}), reverse("app-accounts"))


class ErasureTests(TestCase):
    def setUp(self):
        cache.clear()
        _, self.token = signup(self.client)
        AppAccount.objects.update(is_verified=True)
        api(self.client, "sos", {
            "lat": 8.4962, "lng": 124.6396, "kind": "Need evacuation", "note": "help",
        }, self.token)
        resident = Resident.objects.get()
        SMSLog.objects.create(phone_number=resident.phone_number, body="alert", status="SENT", resident=resident)
        self.account = AppAccount.objects.get()

    def assert_nothing_personal_left(self):
        sos = SosRequest.objects.get()
        self.assertEqual((sos.name, sos.phone, sos.address, sos.note, sos.latitude, sos.longitude, sos.account_id),
                         ("[erased]", "", "", "", 0.0, 0.0, None))
        self.assertEqual(SMSLog.objects.get().phone_number, "[erased]")
        self.assertEqual((Resident.objects.count(), AppAccount.objects.count(), AppToken.objects.count()), (0, 0, 0))

    def test_admin_erase_removes_the_resident_and_scrubs_their_records(self):
        self.client.force_login(staff("boss", ADMIN))
        url = reverse("app-account-erase", args=[self.account.pk])
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertRedirects(self.client.post(url), reverse("app-accounts"))
        self.assert_nothing_personal_left()
        self.assertTrue(AuditLog.objects.filter(username="boss", action="app-account-erase").exists())
        self.assertEqual(api(self.client, "me", token=self.token, method="get").status_code, 401)

    def test_operator_cannot_erase(self):
        self.client.force_login(staff("op", OPERATOR))
        self.assertEqual(self.client.post(reverse("app-account-erase", args=[self.account.pk])).status_code, 403)
        self.assertEqual(Resident.objects.count(), 1)

    def test_deleting_the_resident_on_the_residents_page_scrubs_too(self):
        self.client.force_login(staff("op", OPERATOR))
        self.client.post(reverse("resident-delete", args=[Resident.objects.get().pk]))
        self.assert_nothing_personal_left()

    def test_purge_old_data(self):
        old = timezone.now() - timedelta(days=400)
        SosRequest.objects.update(status="resolved", created_at=old)
        SMSLog.objects.update(created_at=old)
        out = StringIO()
        call_command("purge_old_data", "--dry-run", stdout=out)
        self.assertEqual((SosRequest.objects.count(), SMSLog.objects.count()), (1, 1))
        call_command("purge_old_data", stdout=out)
        self.assertEqual((SosRequest.objects.count(), SMSLog.objects.count()), (0, 0))
        self.assertEqual(Resident.objects.count(), 1)


class BrowserCacheAndLogTests(TestCase):
    def test_pages_with_resident_data_are_not_cached(self):
        self.client.force_login(staff("op", OPERATOR))
        for name in ("residents", "app-accounts", "sos", "sos-data"):
            self.assertIn("no-store", self.client.get(reverse(name))["Cache-Control"], name)

    def test_sms_failures_never_log_the_full_number(self):
        from .sms import send_sms
        with override_settings(SMS_ENABLED=True, SMS_ASYNC=False, SMS_PROVIDER="semaphore", SEMAPHORE_API_KEY="k"):
            with self.assertLogs("monitor.sms", level="ERROR") as logs:
                from unittest.mock import patch
                with patch("monitor.sms._semaphore_post", side_effect=RuntimeError("boom")):
                    send_sms("+639171234567", "x")
        text = " ".join(logs.output)
        self.assertNotIn("+639171234567", text)
        self.assertIn("****", text)


class MigrationEncryptsExistingDataTests(TransactionTestCase):
    """A hub that already holds residents is upgraded: their data must end up encrypted and still readable."""
    migrate_from = [("monitor", "0008_announcement_sms")]
    migrate_to = [("monitor", "0011_residentconversation_residentmessage")]

    def test_old_plain_rows_become_encrypted_and_keep_their_meaning(self):
        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_from)
        old = executor.loader.project_state(self.migrate_from).apps
        OldResident = old.get_model("monitor", "Resident")
        OldSos = old.get_model("monitor", "SosRequest")
        OldAccount = old.get_model("monitor", "AppAccount")
        r = OldResident.objects.create(full_name="Maria Santos", phone_number="+639181112222", address="Purok 1")
        acct = OldAccount.objects.create(resident=r, username="maria", password_hash="x", emergency_contact="09170001111")
        OldSos.objects.create(account=acct, name="Maria Santos", phone="+639181112222", latitude=8.5, longitude=124.6, note="n")

        executor = MigrationExecutor(connection)
        executor.migrate(self.migrate_to)
        for table, column in (("monitor_resident", "full_name"), ("monitor_resident", "phone_number"),
                              ("monitor_resident", "address"), ("monitor_appaccount", "emergency_contact"),
                              ("monitor_sosrequest", "name"), ("monitor_sosrequest", "latitude")):
            self.assertTrue(all(is_encrypted(v) for v in raw(table, column)), f"{table}.{column}")
        resident = Resident.objects.get()
        self.assertEqual((resident.full_name, resident.phone_number, resident.address), ("Maria Santos", "+639181112222", "Purok 1"))
        self.assertEqual(Resident.find_by_phone("0918 111 2222").pk, resident.pk)
        sos = SosRequest.objects.get()
        self.assertEqual((sos.latitude, sos.longitude, sos.name), (8.5, 124.6, "Maria Santos"))
        self.assertEqual(AppAccount.objects.get().emergency_contact, "09170001111")


class AlarmEverywhereTests(TestCase):
    def test_operators_get_the_alarm_on_every_page_and_cannot_switch_sound_off(self):
        self.client.force_login(staff("op", OPERATOR))
        for name in ("dashboard", "residents", "announcements", "sos"):
            html = self.client.get(reverse(name)).content.decode()
            self.assertIn('id="hh-alarm"', html, name)
            self.assertIn("js/alarm.js", html, name)
        sos_page = self.client.get(reverse("sos")).content.decode()
        self.assertNotIn("sound-toggle", sos_page)
        self.assertNotIn("Sound off", sos_page)

    def test_people_without_dispatch_rights_get_no_alarm(self):
        from .roles import VIEWER
        self.client.force_login(staff("view", VIEWER))
        self.assertNotIn('id="hh-alarm"', self.client.get(reverse("dashboard")).content.decode())

    def test_alarm_files_are_served(self):
        from django.contrib.staticfiles import finders
        for name in ("js/alarm.js", "js/alarm-worker.js"):
            self.assertTrue(finders.find(name), name)


class GoogleMapsConfigTests(TestCase):
    def test_no_key_keeps_the_free_map_and_the_strict_policy(self):
        r = self.client.get("/app/maps-config.js")
        self.assertIn('"google": ""', r.content.decode())
        self.assertNotIn("maps.googleapis.com", r["Content-Security-Policy"])

    @override_settings(GOOGLE_MAPS_API_KEY="AIza-test-key")
    def test_key_is_given_to_the_app_and_google_is_allowed_only_then(self):
        r = self.client.get("/app/maps-config.js")
        self.assertIn("AIza-test-key", r.content.decode())
        csp = r["Content-Security-Policy"]
        self.assertIn("script-src 'self' https://maps.googleapis.com", csp)
        self.assertIn("font-src", csp)
        self.assertIn("frame-ancestors 'none'", csp)
        self.assertIn("maps.googleapis.com", self.client.get("/app/")["Content-Security-Policy"])
