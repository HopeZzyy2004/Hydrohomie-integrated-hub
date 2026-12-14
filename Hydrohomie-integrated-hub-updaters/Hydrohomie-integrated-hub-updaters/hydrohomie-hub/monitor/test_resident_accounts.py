import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import (
    Alert, AlertThreshold, Announcement, AppAccount, AuditLog, Resident, SensorNode, SMSLog,
)
from .roles import ADMIN, OPERATOR, VIEWER, set_role
from .services import save_reading

User = get_user_model()
PW = "Str0ng-pass-phrase-77"
SMS_ON = dict(SMS_ENABLED=True, SMS_ASYNC=False, TWILIO_ACCOUNT_SID="ACtest", TWILIO_AUTH_TOKEN="token",
              TWILIO_FROM="+15005550006", TWILIO_MESSAGING_SERVICE_SID="")


def staff(name, role):
    user = User.objects.create_user(name, password=PW)
    set_role(user, role)
    return user


def api(client, path, data=None, token=None, method="post"):
    extra = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    if method == "get":
        return client.get("/api/app/" + path, **extra)
    return client.post("/api/app/" + path, json.dumps(data or {}), content_type="application/json", **extra)


def signup(client, username="juan", phone="0917 123 4567", name="Juan Dela Cruz"):
    r = api(client, "auth/register", {"name": name, "username": username, "phone": phone, "password": "Resident-pass-123!"})
    return r, (r.json().get("token") if r.status_code == 201 else None)


def fake_client():
    client = MagicMock()
    client.messages.create.return_value = SimpleNamespace(sid="SM1", status="queued")
    return client


class OneAccountPerPhoneTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_the_same_number_in_any_format_cannot_register_twice(self):
        self.assertEqual(signup(self.client)[0].status_code, 201)
        for i, phone in enumerate(("09171234567", "+639171234567", "639171234567", "9171234567", "0917-123-4567")):
            cache.clear()
            r, _ = signup(self.client, username=f"other{i}", phone=phone)
            self.assertEqual(r.status_code, 409, phone)
        self.assertEqual(AppAccount.objects.count(), 1)
        self.assertEqual(Resident.objects.count(), 1)

    def test_a_number_added_by_the_office_cannot_be_claimed_by_public_signup(self):
        resident = Resident.objects.create(
            full_name="Office entry", phone_number="+639181112222", address="Purok 4")
        response, _ = signup(self.client, username="first", phone="0918 111 2222")
        self.assertEqual(response.status_code, 409)
        self.assertNotIn(resident.full_name, response.content.decode())
        self.assertNotIn(resident.address, response.content.decode())
        self.assertEqual(AppAccount.objects.count(), 0)

    def test_database_enforces_it_too(self):
        from django.db import IntegrityError, transaction
        _, _ = signup(self.client)
        resident = Resident.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            AppAccount.objects.create(resident=resident, username="dup", password_hash="x")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Resident.objects.create(full_name="Twin", phone_number=resident.phone_number)


class ResidentRoleTests(TestCase):
    def setUp(self):
        cache.clear()
        _, self.token = signup(self.client)

    def test_the_role_is_resident_and_it_cannot_enter_the_dashboard(self):
        me = api(self.client, "me", token=self.token, method="get").json()["user"]
        self.assertEqual(me["role"], "resident")
        self.assertFalse(self.client.login(username="juan", password="Resident-pass-123!"))
        self.assertFalse(User.objects.filter(username="juan").exists())
        for path in ("/dashboard/", "/dashboard/sos/", "/dashboard/app-accounts/", "/api/status/", "/api/nodes/"):
            r = self.client.get(path, HTTP_AUTHORIZATION=f"Bearer {self.token}")
            self.assertIn(r.status_code, (302, 401, 403), path)


class AccountMonitoringTests(TestCase):
    def setUp(self):
        cache.clear()
        _, self.token = signup(self.client)
        self.account = AppAccount.objects.get()
        self.op = staff("op", OPERATOR)
        self.admin = staff("boss", ADMIN)

    def test_list_shows_the_resident_with_role_and_status(self):
        self.client.force_login(self.op)
        html = self.client.get(reverse("app-accounts")).content.decode()
        for text in ("Juan Dela Cruz", "juan", "+639171234567", "Resident", "Active"):
            self.assertIn(text, html)
        self.assertIn("Needs verification", html)
        self.assertIn("juan", self.client.get(reverse("app-accounts"), {"q": "0917"}).content.decode())
        self.assertNotIn("juan", self.client.get(reverse("app-accounts"), {"q": "zzz"}).content.decode())

    def test_only_staff_can_open_it(self):
        self.assertEqual(self.client.get(reverse("app-accounts")).status_code, 302)
        self.client.force_login(staff("viewer", VIEWER))
        self.assertEqual(self.client.get(reverse("app-accounts")).status_code, 403)

    def test_block_signs_the_phone_out_and_stops_sign_in(self):
        self.client.force_login(self.op)
        self.client.post(reverse("app-account-toggle", args=[self.account.pk]))
        self.assertEqual(api(self.client, "me", token=self.token, method="get").status_code, 401)
        self.assertEqual(api(self.client, "auth/login", {"username": "juan", "password": "Resident-pass-123!"}).status_code, 403)
        self.assertTrue(AuditLog.objects.filter(username="op", action="app-account-block").exists())
        self.client.post(reverse("app-account-toggle", args=[self.account.pk]))
        self.assertEqual(api(self.client, "auth/login", {"username": "juan", "password": "Resident-pass-123!"}).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="app-account-unblock").exists())

    def test_sign_out_everywhere(self):
        self.client.force_login(self.op)
        self.client.post(reverse("app-account-signout", args=[self.account.pk]))
        self.assertEqual(api(self.client, "me", token=self.token, method="get").status_code, 401)
        self.assertEqual(api(self.client, "auth/login", {"username": "juan", "password": "Resident-pass-123!"}).status_code, 200)

    def test_changing_the_password_is_admin_only_and_works(self):
        self.client.force_login(self.op)
        self.assertEqual(self.client.get(reverse("app-account-password", args=[self.account.pk])).status_code, 403)
        self.client.force_login(self.admin)
        url = reverse("app-account-password", args=[self.account.pk])
        self.assertEqual(self.client.post(url, {"password": "short"}).status_code, 200)  # too short
        self.assertRedirects(self.client.post(url, {"password": "brand-new-pass-123!"}), reverse("app-accounts"))
        self.assertEqual(api(self.client, "me", token=self.token, method="get").status_code, 401)
        self.assertEqual(api(self.client, "auth/login", {"username": "juan", "password": "Resident-pass-123!"}).status_code, 401)
        self.assertEqual(api(self.client, "auth/login", {"username": "juan", "password": "brand-new-pass-123!"}).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action="app-account-password").exists())

    def test_actions_need_login_and_post(self):
        self.assertEqual(self.client.post(reverse("app-account-toggle", args=[self.account.pk])).status_code, 302)
        self.client.force_login(self.op)
        self.assertEqual(self.client.get(reverse("app-account-toggle", args=[self.account.pk])).status_code, 405)
        self.account.refresh_from_db()
        self.assertTrue(self.account.is_active)

    def test_residents_list_marks_app_users(self):
        Resident.objects.create(full_name="Office only", phone_number="+639170009999")
        self.client.force_login(self.op)
        html = self.client.get(reverse("residents")).content.decode()
        self.assertEqual(html.count('badge text-bg-info">App'), 1)


@override_settings(**SMS_ON)
class DisasterReachesBothChannelsTests(TestCase):
    """A resident who signed up in the app gets the flood alert in the app AND by SMS."""

    def setUp(self):
        cache.clear()
        self.node = SensorNode.objects.create(node_id="Z1", name="Riverside", location="Purok 1",
                                              latitude=8.495, longitude=124.639)
        AlertThreshold.objects.create(node=self.node, alert_distance_cm=100, cooldown_minutes=0)
        _, self.token = signup(self.client)
        Resident.objects.update(receives_sms=True)

    def test_sensor_alert_goes_to_the_app_and_to_sms(self):
        client = fake_client()
        with patch("monitor.sms._make_client", return_value=client):
            save_reading(self.node, 80.0, True)
        sent = [c.kwargs["to"] for c in client.messages.create.call_args_list]
        self.assertEqual(sent, ["+639171234567"])
        feed = api(self.client, "state", token=self.token, method="get").json()["alerts"]
        self.assertEqual([a["level"] for a in feed], ["danger"])
        self.assertEqual(SMSLog.objects.filter(status="SENT").count(), 1)

    def test_resident_who_opted_out_of_sms_still_gets_the_app_alert(self):
        Resident.objects.update(receives_sms=False)
        client = fake_client()
        with patch("monitor.sms._make_client", return_value=client):
            save_reading(self.node, 80.0, True)
        self.assertEqual(client.messages.create.call_count, 0)
        self.assertEqual(len(api(self.client, "state", token=self.token, method="get").json()["alerts"]), 1)


@override_settings(**SMS_ON)
class AnnouncementSmsTests(TestCase):
    def setUp(self):
        cache.clear()
        signup(self.client)
        signup(self.client, username="maria", phone="0918 222 3333", name="Maria")
        Resident.objects.update(receives_sms=True)
        Resident.objects.create(full_name="Opted out", phone_number="+639170001111", receives_sms=False)
        self.client.force_login(staff("op", OPERATOR))
        self.data = {"title": "Evacuate now", "body": "Go to the Barangay Gym.", "level": "danger",
                     "is_active": "on", "publish_to_app": "on"}

    def post(self, **extra):
        client = fake_client()
        with patch("monitor.sms._make_client", return_value=client):
            r = self.client.post(reverse("announcement-add"), {**self.data, **extra})
        return r, client

    def test_ticked_announcement_texts_opted_in_residents_and_shows_in_the_app(self):
        r, client = self.post(send_sms="on")
        self.assertRedirects(r, reverse("announcements"))
        sent = sorted(c.kwargs["to"] for c in client.messages.create.call_args_list)
        self.assertEqual(sent, ["+639171234567", "+639182223333"])
        self.assertIn("Evacuate now", client.messages.create.call_args_list[0].kwargs["body"])
        self.assertEqual(SMSLog.objects.count(), 2)
        self.assertIsNotNone(Announcement.objects.get().sms_sent_at)
        feed = self.client.get("/api/app/state").json()["alerts"]
        self.assertEqual((feed[0]["title"], feed[0]["level"]), ("Evacuate now", "danger"))

    def test_unticked_announcement_sends_no_sms(self):
        _, client = self.post()
        self.assertEqual(client.messages.create.call_count, 0)

    def test_editing_never_texts_twice(self):
        self.post(send_sms="on")
        ann = Announcement.objects.get()
        client = fake_client()
        with patch("monitor.sms._make_client", return_value=client):
            self.client.post(reverse("announcement-edit", args=[ann.pk]), {**self.data, "body": "Updated text.", "send_sms": "on"})
        self.assertEqual(client.messages.create.call_count, 0)

    def test_ticking_later_on_an_old_announcement_sends_once(self):
        self.post()
        ann = Announcement.objects.get()
        client = fake_client()
        with patch("monitor.sms._make_client", return_value=client):
            self.client.post(reverse("announcement-edit", args=[ann.pk]), {**self.data, "send_sms": "on"})
            self.client.post(reverse("announcement-edit", args=[ann.pk]), {**self.data, "send_sms": "on"})
        self.assertEqual(client.messages.create.call_count, 2)

    def test_message_too_long_for_sms_is_refused(self):
        r, client = self.post(send_sms="on", body="x" * 400)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(Announcement.objects.count(), 0)
        self.assertEqual(client.messages.create.call_count, 0)
        self.assertEqual(self.post(body="x" * 400)[0].status_code, 302)  # long is fine without SMS


SEMAPHORE_ON = dict(SMS_ENABLED=True, SMS_ASYNC=False, SMS_PROVIDER="semaphore", SEMAPHORE_API_KEY="key123",
                    SEMAPHORE_SENDER_NAME="", SEMAPHORE_PRIORITY=False)


@override_settings(**SEMAPHORE_ON)
class SemaphoreSmsTests(TestCase):
    def setUp(self):
        cache.clear()

    def ok_reply(self, status="Queued"):
        return [{"message_id": 4242, "recipient": "639171234567", "status": status}]

    def test_message_is_sent_in_semaphores_format_and_logged(self):
        from .sms import send_sms
        with patch("monitor.sms._semaphore_post", return_value=self.ok_reply()) as post:
            log = send_sms("+639171234567", "HydroHomie flood alert near Purok 1.")
        fields = post.call_args.args[0]
        self.assertEqual((fields["apikey"], fields["number"]), ("key123", "639171234567"))
        self.assertNotIn("sendername", fields)
        self.assertEqual((log.status, log.provider_sid, log.error_message), ("SENT", "4242", ""))

    def test_sender_name_is_included_when_set(self):
        from .sms import send_sms
        with override_settings(SEMAPHORE_SENDER_NAME="BRGYKAUSWAG"), \
                patch("monitor.sms._semaphore_post", return_value=self.ok_reply()) as post:
            send_sms("+639171234567", "Hello")
        self.assertEqual(post.call_args.args[0]["sendername"], "BRGYKAUSWAG")

    def test_a_message_starting_with_test_is_not_silently_dropped(self):
        from .sms import send_sms
        with patch("monitor.sms._semaphore_post", return_value=self.ok_reply()) as post:
            send_sms("+639171234567", "Test of the system")
        self.assertTrue(post.call_args.args[0]["message"].startswith("HydroHomie: "))

    def test_failures_are_logged_not_raised(self):
        from .sms import send_sms
        with patch("monitor.sms._semaphore_post", return_value=self.ok_reply("Failed")):
            self.assertEqual(send_sms("+639171234567", "x").status, "FAILED")
        with patch("monitor.sms._semaphore_post", return_value={"apikey": ["Invalid API key"]}):
            log = send_sms("+639171234567", "x")
        self.assertEqual(log.status, "FAILED")
        self.assertIn("Invalid API key", log.error_message)
        with patch("monitor.sms._semaphore_post", side_effect=RuntimeError("Semaphore answered HTTP 403")):
            self.assertIn("403", send_sms("+639171234567", "x").error_message)

    def test_missing_key_is_reported_clearly(self):
        from .sms import send_sms, sms_config_problem
        with override_settings(SEMAPHORE_API_KEY=""):
            self.assertIn("SEMAPHORE_API_KEY", sms_config_problem())
            log = send_sms("+639171234567", "x")
        self.assertEqual(log.status, "FAILED")

    def test_flood_alert_and_announcement_use_semaphore(self):
        signup(self.client)
        Resident.objects.update(receives_sms=True)
        node = SensorNode.objects.create(node_id="Z1", name="Riverside", latitude=8.5, longitude=124.6)
        AlertThreshold.objects.create(node=node, alert_distance_cm=100, cooldown_minutes=0)
        with patch("monitor.sms._semaphore_post", return_value=self.ok_reply()) as post:
            save_reading(node, 80.0, True)
        self.assertEqual(post.call_count, 1)
        self.assertEqual(SMSLog.objects.get().status, "SENT")


IPROG_ON = dict(SMS_ENABLED=True, SMS_ASYNC=False, SMS_PROVIDER="iprog", IPROG_API_TOKEN="tok-secret-123")


@override_settings(**IPROG_ON)
class IprogSmsTests(TestCase):
    def test_message_is_sent_in_iprogs_format_and_logged(self):
        from unittest.mock import patch
        from .models import SMSLog
        from .sms import send_sms
        with patch("monitor.sms._iprog_post", return_value={"status": 200, "message_id": "abc1"}) as post:
            log = send_sms("+639171234567", "Flood warning")
        post.assert_called_once_with({"api_token": "tok-secret-123", "phone_number": "639171234567", "message": "Flood warning"})
        self.assertEqual((log.status, log.provider_sid), (SMSLog.Status.SENT, "abc1"))

    def test_refusal_is_logged_as_failed_and_the_token_is_never_stored(self):
        from unittest.mock import patch
        from .models import SMSLog
        from .sms import send_sms
        with patch("monitor.sms._iprog_post", return_value={"error": "bad token tok-secret-123"}):
            log = send_sms("+639171234567", "x")
        self.assertEqual(log.status, SMSLog.Status.FAILED)
        self.assertNotIn("tok-secret-123", log.error_message)

    def test_network_failure_is_logged_not_raised(self):
        from unittest.mock import patch
        from .models import SMSLog
        from .sms import send_sms
        with patch("monitor.sms._iprog_post", side_effect=RuntimeError("iProg SMS answered HTTP 401")):
            log = send_sms("+639171234567", "x")
        self.assertEqual(log.status, SMSLog.Status.FAILED)

    def test_missing_token_is_reported(self):
        from .sms import sms_config_problem
        with override_settings(IPROG_API_TOKEN=""):
            self.assertIn("IPROG_API_TOKEN", sms_config_problem())
