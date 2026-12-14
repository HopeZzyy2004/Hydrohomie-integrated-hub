import json
from datetime import timedelta

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from pages.models import (EvacuationCenter, HubHeartbeat, PublicAlert, PublicAnnouncement,
                          ZoneStatus)


def zone(**extra):
    values = dict(key="zone-1", name="Riverside", state="normal", level_cm=40.0,
                  measured_at=timezone.now(), latitude=8.48, longitude=124.65)
    values.update(extra)
    return ZoneStatus.objects.create(**values)


def beat(minutes_ago=0):
    return HubHeartbeat.objects.create(pk=1, last_seen=timezone.now() - timedelta(minutes=minutes_ago))


@override_settings(APP_STATE_CACHE_SECONDS=0)
class AppStateTests(TestCase):
    def state(self):
        response = self.client.get(reverse("app-state"))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        return response.json()

    def test_health(self):
        response = self.client.get(reverse("app-health"))
        self.assertTrue(response.json()["ok"])

    def test_empty_state(self):
        data = self.state()
        self.assertEqual((data["sensors"], data["centers"], data["alerts"]), ([], [], []))

    def test_zone_without_coordinates_is_hidden(self):
        zone(latitude=None, longitude=None)
        self.assertEqual(self.state()["sensors"], [])

    def test_status_and_level_mapping(self):
        beat()
        zone(key="a", state="alert", level_cm=120.0)
        zone(key="b", state="watch", level_cm=30.0)
        zone(key="c", state="normal", level_cm=500.0)
        by_id = {s["id"]: s for s in self.state()["sensors"]}
        self.assertEqual((by_id["a"]["status"], by_id["a"]["level"]), ("danger", 1.2))
        self.assertEqual(by_id["b"]["status"], "rising")
        self.assertEqual((by_id["c"]["status"], by_id["c"]["level"]), ("normal", 3.0))

    def test_trend(self):
        beat()
        zone(key="up", level_cm=150.0, prev_level_cm=100.0)
        zone(key="down", level_cm=50.0, prev_level_cm=100.0)
        zone(key="flat", level_cm=100.0, prev_level_cm=101.0)
        trend = {s["id"]: s["trend"] for s in self.state()["sensors"]}
        self.assertEqual(trend, {"up": "rising", "down": "falling", "flat": "steady"})

    def test_online_follows_hub_heartbeat(self):
        zone()
        self.assertFalse(self.state()["sensors"][0]["online"])
        beat(minutes_ago=0)
        self.assertTrue(self.state()["sensors"][0]["online"])
        HubHeartbeat.objects.filter(pk=1).update(last_seen=timezone.now() - timedelta(minutes=10))
        self.assertFalse(self.state()["sensors"][0]["online"])

    def test_offline_zone_is_not_online(self):
        beat()
        zone(state="offline")
        self.assertFalse(self.state()["sensors"][0]["online"])

    def test_road_path_used_or_default(self):
        beat()
        zone(key="drawn", road_path=[[8.0, 124.0], [8.1, 124.1], [8.2, 124.2]])
        zone(key="plain")
        paths = {s["id"]: s["path"] for s in self.state()["sensors"]}
        self.assertEqual(len(paths["drawn"]), 3)
        self.assertEqual(len(paths["plain"]), 2)

    def test_alerts_and_all_clear(self):
        now = timezone.now()
        PublicAlert.objects.create(external_id="alert-1", zone_key="zone-1", zone_name="Riverside",
                                   severity="alert", started_at=now - timedelta(hours=2),
                                   ended_at=now - timedelta(hours=1))
        PublicAlert.objects.create(external_id="alert-2", zone_key="zone-1", zone_name="Riverside",
                                   severity="alert", started_at=now - timedelta(days=5),
                                   ended_at=now - timedelta(days=4))
        ids = {a["id"] for a in self.state()["alerts"]}
        self.assertEqual(ids, {"al-%d" % PublicAlert.objects.get(external_id="alert-1").pk,
                               "ac-%d" % PublicAlert.objects.get(external_id="alert-1").pk})

    def test_announcements_window_and_level(self):
        now = timezone.now()
        PublicAnnouncement.objects.create(external_id="n1", title="Stay safe", body="x" * 400,
                                          published_at=now, level="warning")
        PublicAnnouncement.objects.create(external_id="n2", title="Old", body="x",
                                          published_at=now - timedelta(days=30))
        PublicAnnouncement.objects.create(external_id="n3", title="Hidden", body="x",
                                          published_at=now, is_active=False)
        notes = [a for a in self.state()["alerts"] if a["id"].startswith("an-")]
        self.assertEqual(len(notes), 1)
        self.assertEqual((notes[0]["level"], len(notes[0]["body"])), ("warning", 300))

    def test_centers(self):
        EvacuationCenter.objects.create(external_id="c1", name="Gym", latitude=8.5, longitude=124.6,
                                        capacity=100, occupied=250, contact_phone="0917 123 4567")
        center = self.state()["centers"][0]
        self.assertEqual((center["name"], center["occupied"], center["open"]), ("Gym", 100, True))


@override_settings(INGEST_TOKEN="test-token")
class IngestExtensionTests(TestCase):
    def push(self, **payload):
        body = {"schema": 1, "sent_at": timezone.now().isoformat(timespec="seconds")}
        body.update(payload)
        return self.client.post(reverse("ingest"), data=json.dumps(body),
                                content_type="application/json",
                                HTTP_AUTHORIZATION="Bearer test-token")

    def zone(self, **extra):
        item = {"key": "zone-1", "name": "Riverside", "state": "normal", "level_cm": 40,
                "measured_at": timezone.now().isoformat(timespec="seconds")}
        item.update(extra)
        return item

    def test_legacy_payload_still_works(self):
        self.assertEqual(self.push(zones=[self.zone()], replace=["zones"]).status_code, 200)
        self.assertIsNone(ZoneStatus.objects.get().latitude)

    def test_coordinates_and_path_saved(self):
        response = self.push(zones=[self.zone(lat=8.48, lng=124.65, path=[[8.0, 124.0], [8.1, 124.1]])])
        self.assertEqual(response.status_code, 200)
        saved = ZoneStatus.objects.get()
        self.assertEqual((saved.latitude, saved.longitude, len(saved.road_path)), (8.48, 124.65, 2))

    def test_previous_level_is_tracked(self):
        self.push(zones=[self.zone(level_cm=40)])
        self.push(zones=[self.zone(level_cm=70)])
        self.assertEqual(ZoneStatus.objects.get().prev_level_cm, 40.0)
        self.push(zones=[self.zone(level_cm=70)])
        self.assertEqual(ZoneStatus.objects.get().prev_level_cm, 40.0)

    def test_bad_coordinates_are_rejected_and_nothing_saved(self):
        for extra in ({"lat": 123, "lng": 10}, {"lat": 10}, {"lat": "8", "lng": 10},
                      {"lat": True, "lng": 10}):
            self.assertEqual(self.push(zones=[self.zone(**extra)]).status_code, 400, extra)
        self.assertEqual(ZoneStatus.objects.count(), 0)

    def test_bad_paths_are_rejected(self):
        self.assertEqual(self.push(zones=[self.zone(lat=8, lng=124, path=[[1, 2, 3]])]).status_code, 400)
        self.assertEqual(self.push(zones=[self.zone(lat=8, lng=124, path=[[1, 2]] * 31)]).status_code, 400)
        self.assertEqual(self.push(zones=[self.zone(lat=8, lng=124, path="nope")]).status_code, 400)

    def center(self, **extra):
        item = {"id": "c1", "name": "Gym", "lat": 8.5, "lng": 124.6, "capacity": 100,
                "occupied": 5, "open": True, "phone": "+63 917 123 4567"}
        item.update(extra)
        return item

    def test_centers_saved_and_replaced(self):
        self.assertEqual(self.push(centers=[self.center(), self.center(id="c2", name="School")],
                                   replace=["centers"]).status_code, 200)
        self.assertEqual(EvacuationCenter.objects.count(), 2)
        self.push(centers=[self.center()], replace=["centers"])
        self.assertEqual(list(EvacuationCenter.objects.values_list("external_id", flat=True)), ["c1"])

    def test_bad_centers_are_rejected(self):
        for extra in ({"phone": "<script>"}, {"capacity": -1}, {"capacity": 1.5}, {"open": "yes"},
                      {"lat": None}, {"id": "bad id"}):
            self.assertEqual(self.push(centers=[self.center(**extra)]).status_code, 400, extra)
        self.assertEqual(EvacuationCenter.objects.count(), 0)

    def test_announcement_level(self):
        note = {"id": "n1", "title": "Hi", "body": "Body", "level": "danger",
                "published_at": timezone.now().isoformat(timespec="seconds")}
        self.assertEqual(self.push(announcements=[note]).status_code, 200)
        self.assertEqual(PublicAnnouncement.objects.get().level, "danger")
        note["level"] = "panic"
        self.assertEqual(self.push(announcements=[note]).status_code, 400)

    def test_wrong_token_is_still_rejected(self):
        response = self.client.post(reverse("ingest"), data="{}", content_type="application/json",
                                    HTTP_AUTHORIZATION="Bearer nope")
        self.assertEqual(response.status_code, 401)


class PwaServeTests(TestCase):
    def test_app_page_and_headers(self):
        response = self.client.get("/app/")
        self.assertEqual(response.status_code, 200)
        csp = response["Content-Security-Policy"]
        self.assertIn("script-src 'self';", csp)
        self.assertNotIn("unpkg", csp)
        self.assertNotIn("unsafe-eval", csp)
        self.assertIn("geolocation=(self)", response["Permissions-Policy"])
        self.assertEqual(response["Service-Worker-Allowed"], "/app/")

    def test_app_files_and_redirect(self):
        self.assertIn(b"/api/app", b"".join(self.client.get("/app/js/config.js").streaming_content))
        self.assertEqual(self.client.get("/app/vendor/leaflet/leaflet.js").status_code, 200)
        self.assertEqual(self.client.get("/app").status_code, 302)

    def test_page_loads_nothing_from_other_sites(self):
        html = b"".join(self.client.get("/app/").streaming_content).decode()
        self.assertNotIn("unpkg.com", html)
        self.assertNotIn("googleapis", html)

    def test_cannot_read_outside_the_app_folder(self):
        for path in ("/app/..%2Fmanage.py", "/app/..%2F..%2Fsite_config%2Fsettings.py", "/app/%2e%2e/manage.py"):
            self.assertEqual(self.client.get(path).status_code, 404, path)


class ClosedRoutesTests(TestCase):
    def test_sign_in_and_sos_are_closed(self):
        for name in ("app-login", "app-register", "app-sos"):
            response = self.client.post(reverse(name), data="{}", content_type="application/json")
            self.assertEqual(response.status_code, 503, name)

    def test_me_requires_sign_in(self):
        self.assertEqual(self.client.get(reverse("app-me")).status_code, 401)
