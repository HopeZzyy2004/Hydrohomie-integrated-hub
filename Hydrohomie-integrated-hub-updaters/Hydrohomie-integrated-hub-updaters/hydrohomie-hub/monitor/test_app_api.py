import json
from datetime import timedelta

from django.core.cache import cache
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from .forms import AnnouncementForm, EvacuationCenterForm, NodeForm
from .models import (
    Alert, AlertThreshold, Announcement, AppAccount, AppToken, AuditLog, EvacuationCenter,
    Resident, ResidentConversation, ResidentMessage, SensorNode, SensorReading, SosRequest,
)
from .roles import ADMIN, OPERATOR, VIEWER, set_role
from .sos import normalize_phone

User = get_user_model()
PW = "Str0ng-pass-phrase-77"
API = "/api/app/"


def post(client, path, data=None, token=None):
    extra = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    return client.post(API + path, json.dumps(data or {}), content_type="application/json", **extra)


def get(client, path, token=None):
    extra = {"HTTP_AUTHORIZATION": f"Bearer {token}"} if token else {}
    return client.get(API + path, **extra)


def signup(client, username="juan", phone="0917 123 4567", name="Juan Dela Cruz"):
    r = post(client, "auth/register", {"name": name, "username": username, "phone": phone,
                                       "password": "Resident-pass-123!", "address": "NHA", "emergencyContact": "09175550000"})
    return r, (r.json().get("token") if r.status_code == 201 else None)


def staff(name, role):
    user = User.objects.create_user(name, password=PW)
    set_role(user, role)
    return user


class AppTestCase(TestCase):
    def setUp(self):
        cache.clear()


class ClientIpTests(TestCase):
    @override_settings(TRUSTED_PROXY_IPS=["10.0.0.2"])
    def test_forwarded_client_ip_is_trusted_only_from_configured_proxy(self):
        from .appapi import _client_ip

        factory = RequestFactory()
        untrusted = factory.get(
            "/",
            REMOTE_ADDR="198.51.100.10",
            HTTP_X_HH_CLIENT_IP="203.0.113.8",
            HTTP_X_FORWARDED_FOR="203.0.113.9",
        )
        self.assertEqual(_client_ip(untrusted), "198.51.100.10")

        trusted = factory.get(
            "/",
            REMOTE_ADDR="10.0.0.2",
            HTTP_X_HH_CLIENT_IP="203.0.113.8",
        )
        self.assertEqual(_client_ip(trusted), "203.0.113.8")


class PhoneNumberTests(TestCase):
    def test_philippine_formats_are_normalised(self):
        for raw in ("0917 123 4567", "09171234567", "+639171234567", "639171234567", "9171234567", "0917-123-4567"):
            self.assertEqual(normalize_phone(raw), "+639171234567", raw)

    def test_bad_numbers_are_rejected(self):
        for raw in ("", "0917", "12345678901", "+14155550123", "abc"):
            self.assertIsNone(normalize_phone(raw), raw)


class AccountTests(AppTestCase):
    def test_register_creates_resident_and_hashed_token(self):
        r, token = signup(self.client)
        self.assertEqual(r.status_code, 201)
        body = r.json()
        self.assertEqual(body["user"]["phone"], "+639171234567")
        resident = Resident.find_by_phone("+639171234567")
        self.assertEqual(resident.full_name, "Juan Dela Cruz")
        self.assertFalse(resident.receives_sms)
        self.assertEqual(resident.app_account.username, "juan")
        self.assertFalse(resident.app_account.is_verified)
        self.assertNotIn("Resident-pass-123!", AppAccount.objects.get().password_hash)
        self.assertFalse(AppToken.objects.filter(key_hash=token).exists(), "raw token must not be stored")
        self.assertEqual(AppToken.objects.count(), 1)

    def test_register_validation(self):
        self.assertEqual(post(self.client, "auth/register", {"name": "A", "username": "ab", "phone": "0917 123 4567", "password": "Resident-pass-123!"}).status_code, 400)
        self.assertEqual(post(self.client, "auth/register", {"name": "A", "username": "abc", "phone": "0917", "password": "Resident-pass-123!"}).status_code, 400)
        self.assertEqual(post(self.client, "auth/register", {"name": "A", "username": "abc", "phone": "0917 123 4567", "password": "short"}).status_code, 400)
        self.assertEqual(Resident.objects.count(), 0)

    def test_duplicates_are_refused(self):
        signup(self.client)
        self.assertEqual(signup(self.client, username="juan", phone="0918 000 0000")[0].status_code, 409)
        self.assertEqual(signup(self.client, username="other", phone="09171234567")[0].status_code, 409)

    def test_existing_resident_record_cannot_be_claimed_by_public_signup(self):
        resident = Resident.objects.create(full_name="Registered By Office", phone_number="+639171234567", address="Purok 3")
        r, _ = signup(self.client)
        self.assertEqual(r.status_code, 409)
        self.assertNotIn(resident.full_name, r.content.decode())
        self.assertNotIn(resident.address, r.content.decode())
        self.assertEqual(Resident.objects.count(), 1)
        self.assertEqual(Resident.objects.get().full_name, "Registered By Office")

    def test_token_expires_after_absolute_maximum_age(self):
        _, token = signup(self.client)
        AppToken.objects.update(created_at=timezone.now() - timedelta(days=31))
        self.assertEqual(get(self.client, "me", token).status_code, 401)

    def test_login_by_username_or_phone(self):
        signup(self.client)
        self.assertEqual(post(self.client, "auth/login", {"username": "JUAN", "password": "Resident-pass-123!"}).status_code, 200)
        self.assertEqual(post(self.client, "auth/login", {"username": "0917 123 4567", "password": "Resident-pass-123!"}).status_code, 200)
        self.assertEqual(post(self.client, "auth/login", {"username": "juan", "password": "wrong"}).status_code, 401)
        self.assertEqual(post(self.client, "auth/login", {"username": "nobody", "password": "x"}).status_code, 401)

    def test_login_is_rate_limited(self):
        signup(self.client)
        codes = [post(self.client, "auth/login", {"username": "juan", "password": "bad"}).status_code for _ in range(12)]
        self.assertEqual(codes[:10], [401] * 10)
        self.assertEqual(codes[10], 429)
        self.assertEqual(post(self.client, "auth/login", {"username": "juan", "password": "Resident-pass-123!"}).status_code, 429)

    def test_blocked_account_cannot_sign_in_and_token_stops_working(self):
        r, token = signup(self.client)
        AppAccount.objects.update(is_active=False)
        self.assertEqual(get(self.client, "me", token).status_code, 401)
        self.assertEqual(post(self.client, "auth/login", {"username": "juan", "password": "Resident-pass-123!"}).status_code, 403)

    def test_me_needs_a_token_and_logout_revokes_it(self):
        _, token = signup(self.client)
        self.assertEqual(get(self.client, "me").status_code, 401)
        self.assertEqual(get(self.client, "me", "garbage").status_code, 401)
        self.assertEqual(get(self.client, "me", token).json()["user"]["username"], "juan")
        self.assertEqual(post(self.client, "auth/logout", token=token).status_code, 200)
        self.assertEqual(get(self.client, "me", token).status_code, 401)

    def test_only_five_phones_stay_signed_in(self):
        signup(self.client)
        for _ in range(6):
            post(self.client, "auth/login", {"username": "juan", "password": "Resident-pass-123!"})
        self.assertEqual(AppToken.objects.count(), 5)

    def test_resident_token_is_useless_on_staff_api_and_pages(self):
        _, token = signup(self.client)
        self.assertIn(self.client.get("/api/status/", HTTP_AUTHORIZATION=f"Token {token}").status_code, (401, 403))
        self.assertIn(self.client.get("/api/status/", HTTP_AUTHORIZATION=f"Bearer {token}").status_code, (401, 403))
        self.assertEqual(self.client.get("/dashboard/sos/data/").status_code, 302)

    def test_wrong_method_and_bad_json(self):
        self.assertEqual(self.client.get(API + "auth/login").status_code, 405)
        r = self.client.post(API + "auth/login", "{nope", content_type="application/json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("no-store", r["Cache-Control"])


class StateTests(AppTestCase):
    def setUp(self):
        super().setUp()
        self.node = SensorNode.objects.create(node_id="Z1", name="School Rd", latitude=8.4985, longitude=124.638,
                                              sensor_height_cm=300, road_path="8.4985, 124.6362\n8.4985, 124.6398")
        AlertThreshold.objects.create(node=self.node, alert_distance_cm=100)

    def reading(self, distance, float_on=False):
        r = SensorReading.objects.create(node=self.node, distance_cm=distance, float_triggered=float_on)
        self.node.last_seen = r.created_at
        self.node.save(update_fields=["last_seen"])
        return r

    def sensor(self):
        return get(self.client, "state").json()["sensors"][0]

    def test_health(self):
        self.assertTrue(get(self.client, "health").json()["ok"])

    def test_level_status_and_trend(self):
        self.reading(250)
        s = self.sensor()
        self.assertEqual((s["id"], s["status"], s["level"], s["online"]), ("Z1", "normal", 0.5, True))
        self.assertEqual(s["path"], [[8.4985, 124.6362], [8.4985, 124.6398]])
        self.reading(180, True)
        s = self.sensor()
        self.assertEqual(s["level"], 1.2)
        self.assertEqual(s["trend"], "rising")
        self.assertEqual(s["status"], "rising", "one sensor high is a check, not an alert")

    def test_active_alert_makes_the_zone_danger(self):
        r = self.reading(80, True)
        Alert.objects.create(node=self.node, reading=r, distance_cm=80, threshold_cm=100)
        self.assertEqual(self.sensor()["status"], "danger")

    def test_unknown_level_is_null_not_invented(self):
        self.node.sensor_height_cm = None
        self.node.save()
        self.reading(80)
        self.assertIsNone(self.sensor()["level"])

    def test_offline_zone_is_flagged(self):
        self.reading(250)
        SensorNode.objects.update(last_seen=timezone.now() - timezone.timedelta(minutes=10))
        self.assertFalse(self.sensor()["online"])

    def test_nodes_without_coordinates_or_inactive_are_hidden(self):
        SensorNode.objects.create(node_id="Z2", name="No GPS")
        SensorNode.objects.create(node_id="Z3", name="Off", latitude=8.5, longitude=124.6, is_active=False)
        self.assertEqual([s["id"] for s in get(self.client, "state").json()["sensors"]], ["Z1"])

    def test_default_road_when_none_drawn(self):
        self.node.road_path = ""
        self.node.save()
        self.assertEqual(len(self.sensor()["path"]), 2)

    def test_alert_then_all_clear_appear_in_the_feed(self):
        a = Alert.objects.create(node=self.node, distance_cm=80, threshold_cm=100)
        feed = get(self.client, "state").json()["alerts"]
        self.assertEqual([(i["id"], i["level"]) for i in feed], [(f"al-{a.pk}", "danger")])
        a.status, a.resolved_at = Alert.Status.RESOLVED, timezone.now()
        a.save()
        levels = {i["level"] for i in get(self.client, "state").json()["alerts"]}
        self.assertEqual(levels, {"danger", "clear"})

    def test_announcements_reach_the_app_with_their_level(self):
        Announcement.objects.create(title="Evacuate Purok 4", body="Go to Center A", level="danger")
        Announcement.objects.create(title="Hidden", body="x", publish_to_app=False)
        Announcement.objects.create(title="Inactive", body="x", is_active=False)
        feed = get(self.client, "state").json()["alerts"]
        self.assertEqual([(i["title"], i["level"]) for i in feed], [("Evacuate Purok 4", "danger")])

    def test_evacuation_centers(self):
        c = EvacuationCenter.objects.create(name="Gym", latitude=8.5, longitude=124.64, capacity=100, occupied=40)
        data = get(self.client, "state").json()["centers"]
        self.assertEqual((data[0]["id"], data[0]["capacity"], data[0]["occupied"], data[0]["open"]), (f"ec-{c.pk}", 100, 40, True))

    def test_state_includes_me_only_with_a_valid_token(self):
        _, token = signup(self.client)
        self.assertNotIn("me", get(self.client, "state").json())
        self.assertNotIn("me", get(self.client, "state", "bad").json())
        self.assertEqual(get(self.client, "state", token).json()["me"]["user"]["username"], "juan")


class SosFlowTests(AppTestCase):
    def setUp(self):
        super().setUp()
        _, self.token = signup(self.client)
        AppAccount.objects.update(is_verified=True)
        self.op = staff("dispatcher", OPERATOR)

    def send(self, **extra):
        body = {"lat": 8.4962, "lng": 124.6396, "accuracy": 12, "kind": "Need evacuation", "note": "Water at the door"}
        body.update(extra)
        return post(self.client, "sos", body, self.token)

    def phone_status(self):
        me = get(self.client, "state", self.token).json()["me"]["activeSos"]
        return me["status"] if me else None

    def test_full_flow_dispatcher_updates_reach_the_phone(self):
        r = self.send()
        self.assertEqual(r.status_code, 201)
        sos = r.json()
        self.assertEqual((sos["status"], sos["lat"], sos["lng"], sos["name"]), ("sent", 8.4962, 124.6396, "Juan Dela Cruz"))
        self.assertEqual(sos["phone"], "+639171234567")
        self.client.force_login(self.op)
        for status in ("received", "dispatched", "arrived"):
            resp = self.client.post(reverse("sos-status", args=[sos["id"]]), {"status": status})
            self.assertEqual(resp.status_code, 200, status)
            self.assertEqual(self.phone_status(), status)
        history = get(self.client, "me", self.token).json()["activeSos"]["history"]
        self.assertEqual([h["status"] for h in history], ["sent", "received", "dispatched", "arrived"])
        self.assertEqual(history[-1]["by"], "dispatcher")
        # resident taps "I've been found"
        done = post(self.client, f"sos/{sos['id']}/found", token=self.token).json()
        self.assertEqual(done["status"], "resolved")
        self.assertIsNone(self.phone_status())

    def test_second_request_updates_the_same_one(self):
        first = self.send().json()
        again = self.send(lat=8.5, lng=124.7)
        self.assertEqual(again.status_code, 200)
        self.assertEqual(again.json()["id"], first["id"])
        self.assertEqual(SosRequest.objects.count(), 1)
        self.assertEqual(SosRequest.objects.get().latitude, 8.5)

    def test_location_follows_the_phone(self):
        sos = self.send().json()
        r = post(self.client, f"sos/{sos['id']}/location", {"lat": 8.51, "lng": 124.65, "accuracy": 5}, self.token)
        self.assertEqual((r.json()["lat"], r.json()["lng"], r.json()["accuracy"]), (8.51, 124.65, 5))

    def test_resident_can_cancel_and_finished_request_is_frozen(self):
        sos = self.send().json()
        self.assertEqual(post(self.client, f"sos/{sos['id']}/cancel", token=self.token).json()["status"], "cancelled")
        post(self.client, f"sos/{sos['id']}/location", {"lat": 1, "lng": 1}, self.token)
        self.assertEqual(SosRequest.objects.get().latitude, 8.4962)
        self.client.force_login(self.op)
        self.assertEqual(self.client.post(reverse("sos-status", args=[sos["id"]]), {"status": "dispatched"}).status_code, 409)

    def test_bad_coordinates_and_no_token(self):
        self.assertEqual(self.send(lat="x").status_code, 400)
        self.assertEqual(self.send(lat=95).status_code, 400)
        self.assertEqual(post(self.client, "sos", {"lat": 1, "lng": 1}).status_code, 401)
        self.assertEqual(SosRequest.objects.count(), 0)

    def test_unverified_account_cannot_send_sos(self):
        AppAccount.objects.update(is_verified=False)
        r = self.send()
        self.assertEqual(r.status_code, 403)
        self.assertEqual(SosRequest.objects.count(), 0)

    def test_sos_requires_known_category_and_details_for_other(self):
        self.assertEqual(self.send(kind="Unknown").status_code, 400)
        self.assertEqual(self.send(kind="Other", note=" ").status_code, 400)
        self.assertEqual(SosRequest.objects.count(), 0)

    def test_another_resident_cannot_touch_my_request(self):
        sos = self.send().json()
        _, other = signup(self.client, username="maria", phone="0918 222 3333", name="Maria")
        for action in ("location", "cancel", "found"):
            r = post(self.client, f"sos/{sos['id']}/{action}", {"lat": 1, "lng": 1}, other)
            self.assertEqual(r.status_code, 404, action)
        self.assertEqual(SosRequest.objects.get().status, "sent")

    def test_dispatcher_data_feed_has_exact_location_and_contacts(self):
        self.send()
        self.client.force_login(self.op)
        data = self.client.get(reverse("sos-data")).json()["requests"]
        self.assertEqual(len(data), 1)
        self.assertEqual((data[0]["lat"], data[0]["lng"], data[0]["accuracy"]), (8.4962, 124.6396, 12))
        self.assertEqual((data[0]["phone"], data[0]["emergencyContact"]), ("+639171234567", "09175550000"))

    def test_unknown_status_is_refused(self):
        sos = self.send().json()
        self.client.force_login(self.op)
        self.assertEqual(self.client.post(reverse("sos-status", args=[sos["id"]]), {"status": "cancelled"}).status_code, 400)
        self.assertEqual(self.client.post(reverse("sos-status", args=[sos["id"]]), {"status": "nope"}).status_code, 400)

    def test_dispatch_is_recorded_in_the_audit_log(self):
        sos = self.send().json()
        self.client.force_login(self.op)
        self.client.post(reverse("sos-status", args=[sos["id"]]), {"status": "dispatched"})
        self.assertTrue(AuditLog.objects.filter(username="dispatcher", action="sos-status").exists())

    def test_sos_flood_is_limited(self):
        for _ in range(3):
            sos_response = self.send()
            self.assertIn(sos_response.status_code, (200, 201))
            post(self.client, f"sos/{sos_response.json()['id']}/cancel", token=self.token)
        self.assertEqual(self.send().status_code, 429)


class ResidentMessagingTests(AppTestCase):
    def setUp(self):
        super().setUp()
        _, self.token = signup(self.client)
        self.account = AppAccount.objects.get()

    def test_resident_messages_are_private_and_encrypted_at_rest(self):
        response = post(self.client, "messages", {"body": "Where is the nearest shelter?"}, self.token)
        self.assertEqual(response.status_code, 201)
        conversation = ResidentConversation.objects.get(account=self.account)
        message = conversation.messages.get()
        self.assertEqual(message.body, "Where is the nearest shelter?")
        with connection.cursor() as cursor:
            cursor.execute("SELECT body FROM monitor_residentmessage WHERE id = %s", [message.pk])
            stored_body = cursor.fetchone()[0]
        self.assertTrue(stored_body.startswith("enc1:"))
        self.assertNotIn("nearest shelter", stored_body)

        _, other_token = signup(self.client, username="maria", phone="0918 222 3333", name="Maria")
        self.assertEqual(get(self.client, "messages", other_token).json()["messages"], [])

    def test_message_validation_and_sign_in_are_required(self):
        self.assertEqual(get(self.client, "messages").status_code, 401)
        self.assertEqual(post(self.client, "messages", {"body": "question"}).status_code, 401)
        self.assertEqual(post(self.client, "messages", {"body": "  "}, self.token).status_code, 400)
        self.assertEqual(post(self.client, "messages", {"body": "x" * 1001}, self.token).status_code, 400)
        self.assertEqual(ResidentMessage.objects.count(), 0)

    def test_staff_inbox_marks_messages_read_and_can_reply(self):
        posted = post(self.client, "messages", {"body": "Need information"}, self.token)
        conversation = ResidentConversation.objects.get(account=self.account)
        self.assertFalse(conversation.messages.get().read_by_staff)

        self.client.force_login(staff("viewer", VIEWER))
        self.assertEqual(self.client.get(reverse("resident-messages")).status_code, 403)
        self.client.force_login(staff("operator", OPERATOR))
        inbox_url = reverse("resident-messages")
        self.assertEqual(self.client.get(inbox_url).status_code, 200)
        resident_message = conversation.messages.get()
        resident_message.refresh_from_db()
        self.assertTrue(resident_message.read_by_staff)

        response = self.client.post(inbox_url, {
            "conversation": conversation.pk,
            "body": "The community gym is open.",
        })
        self.assertRedirects(response, f"{inbox_url}?conversation={conversation.pk}")
        reply = conversation.messages.get(sender=ResidentMessage.Sender.STAFF)
        self.assertEqual(reply.staff_user.username, "operator")
        self.assertFalse(reply.read_by_resident)
        self.assertIn("The community gym is open.", [
            item["body"] for item in get(self.client, "messages", self.token).json()["messages"]
        ])
        reply.refresh_from_db()
        self.assertTrue(reply.read_by_resident)
        self.assertTrue(AuditLog.objects.filter(action="resident-message-reply").exists())


class StaffAccessTests(AppTestCase):
    def test_pages_need_operator(self):
        names = ("sos", "sos-data", "centers", "center-add")
        for name in names:
            self.assertEqual(self.client.get(reverse(name)).status_code, 302, name)
        self.client.force_login(staff("viewer", VIEWER))
        for name in names:
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)
        self.client.force_login(staff("op", OPERATOR))
        for name in names:
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)

    def test_account_verification_and_provisioning_are_operator_only(self):
        resident = Resident.objects.create(full_name="Office resident", phone_number="+639171234567")
        verify_url = reverse("app-account-add")
        self.assertEqual(self.client.get(verify_url).status_code, 302)
        self.client.force_login(staff("viewer", VIEWER))
        self.assertEqual(self.client.get(verify_url).status_code, 403)

        self.client.force_login(staff("op", OPERATOR))
        data = {
            "resident": resident.pk,
            "username": "office-resident",
            "password": "Riverbank-Safe-2026",
            "emergency_contact": "09175550000",
            "is_verified": "on",
        }
        response = self.client.post(verify_url, data)
        self.assertRedirects(response, reverse("app-accounts"))
        account = AppAccount.objects.get()
        self.assertEqual(account.resident, resident)
        self.assertTrue(account.is_verified)
        self.assertTrue(AuditLog.objects.filter(action="app-account-create").exists())

        self.client.post(reverse("app-account-verify", args=[account.pk]))
        account.refresh_from_db()
        self.assertFalse(account.is_verified)
        self.assertTrue(AuditLog.objects.filter(action="app-account-unverify").exists())

    def test_status_change_needs_csrf_and_login(self):
        _, token = signup(self.client)
        AppAccount.objects.update(is_verified=True)
        sos = post(self.client, "sos", {"lat": 1, "lng": 1, "kind": "Trapped"}, token).json()
        self.assertEqual(self.client.post(reverse("sos-status", args=[sos["id"]]), {"status": "received"}).status_code, 302)
        self.assertEqual(SosRequest.objects.get().status, "sent")

    def test_center_crud_and_validation(self):
        self.client.force_login(staff("op", OPERATOR))
        data = {"name": "Gym", "address": "Kauswagan", "latitude": 8.5, "longitude": 124.6, "capacity": 100,
                "occupied": 150, "is_open": "on", "contact_phone": ""}
        self.assertEqual(self.client.post(reverse("center-add"), data).status_code, 200)  # occupied > capacity
        data["occupied"] = 20
        self.assertRedirects(self.client.post(reverse("center-add"), data), reverse("centers"))
        c = EvacuationCenter.objects.get()
        data["occupied"] = 55
        self.client.post(reverse("center-edit", args=[c.pk]), data)
        c.refresh_from_db()
        self.assertEqual(c.occupied, 55)
        self.assertEqual(get(self.client, "state").json()["centers"][0]["occupied"], 55)
        self.client.post(reverse("center-delete", args=[c.pk]))
        self.assertEqual(EvacuationCenter.objects.count(), 0)

    def test_announcement_created_in_admin_reaches_phones(self):
        self.client.force_login(staff("op", OPERATOR))
        r = self.client.post(reverse("announcement-add"), {"title": "Flood warning", "body": "Move to higher ground",
                                                           "level": "danger", "is_active": "on", "publish_to_app": "on"})
        self.assertRedirects(r, reverse("announcements"))
        feed = get(Client_anon(), "state").json()["alerts"]
        self.assertEqual((feed[0]["title"], feed[0]["level"]), ("Flood warning", "danger"))

    def test_announcement_form_defaults(self):
        form = AnnouncementForm({"title": "t", "body": "b", "is_active": "on"})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data["level"], "info")


def Client_anon():
    from django.test import Client
    return Client()


class NodeFormTests(TestCase):
    base = {"node_id": "Z9", "name": "Zone", "location": "", "is_active": "on"}

    def test_valid_map_position(self):
        f = NodeForm({**self.base, "latitude": "8.5", "longitude": "124.6", "road_path": "8.5, 124.6\n8.5, 124.7"})
        self.assertTrue(f.is_valid(), f.errors)

    def test_map_fields_are_optional(self):
        self.assertTrue(NodeForm(self.base).is_valid())

    def test_bad_road_lines_and_half_coordinates(self):
        self.assertFalse(NodeForm({**self.base, "road_path": "hello"}).is_valid())
        self.assertFalse(NodeForm({**self.base, "road_path": "8.5, 124.6"}).is_valid())
        self.assertFalse(NodeForm({**self.base, "latitude": "8.5"}).is_valid())


class PhoneAppServingTests(TestCase):
    def test_app_is_served_with_the_headers_it_needs(self):
        r = self.client.get("/app/")
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("unpkg.com", r["Content-Security-Policy"])
        self.assertIn("geolocation=(self)", r["Permissions-Policy"])
        self.assertEqual(self.client.get("/app/sw.js")["Service-Worker-Allowed"], "/app/")
        self.assertEqual(self.client.get("/app/js/config.js").status_code, 200)
        self.assertEqual(self.client.get("/app/vendor/leaflet/leaflet.js").status_code, 200)
        self.assertEqual(self.client.get("/app/vendor/leaflet/leaflet.css").status_code, 200)
        self.assertRedirects(self.client.get("/app"), "/app/", fetch_redirect_response=False)

    def test_admin_pages_keep_the_strict_policy(self):
        self.client.force_login(staff("op", OPERATOR))
        r = self.client.get(reverse("sos"))
        self.assertNotIn("unpkg.com", r["Content-Security-Policy"])
        self.assertIn("geolocation=()", r["Permissions-Policy"])

    def test_cannot_read_outside_the_app_folder(self):
        for path in ("/app/../manage.py", "/app/..%2fmanage.py", "/app/%2e%2e/.env"):
            self.assertIn(self.client.get(path).status_code, (400, 404), path)
