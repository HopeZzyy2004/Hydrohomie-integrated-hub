import json

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from pages.models import SCOPE_INGEST, SCOPE_SYNC, DeviceToken, ZoneStatus


class DeviceIngestTests(TestCase):
    def push(self, token, key="zone-1"):
        body = {"schema": 1, "sent_at": timezone.now().isoformat(timespec="seconds"),
                "zones": [{"key": key, "name": "Riverside", "state": "normal", "level_cm": 40,
                           "measured_at": timezone.now().isoformat(timespec="seconds")}]}
        return self.client.post(reverse("ingest"), data=json.dumps(body),
                                content_type="application/json",
                                HTTP_AUTHORIZATION=f"Bearer {token}")

    def device(self, scopes=(SCOPE_INGEST, SCOPE_SYNC)):
        return DeviceToken.issue("Laptop 2", list(scopes))

    @override_settings(INGEST_TOKEN="")
    def test_an_enrolled_device_can_publish_without_the_shared_token(self):
        _, token = self.device()
        self.assertEqual(self.push(token).status_code, 200)
        self.assertEqual(ZoneStatus.objects.get().key, "zone-1")

    def test_the_ingest_scope_is_required(self):
        _, token = self.device(scopes=(SCOPE_SYNC,))
        self.assertEqual(self.push(token).status_code, 403)
        self.assertEqual(ZoneStatus.objects.count(), 0)

    def test_a_revoked_device_is_refused(self):
        device, token = self.device()
        device.revoke()
        self.assertEqual(self.push(token).status_code, 401)

    def test_a_wrong_secret_is_refused(self):
        device, _ = self.device()
        self.assertEqual(self.push(f"hh_{device.prefix}_not-the-secret").status_code, 401)
        self.assertEqual(self.push("hh_unknown_whatever").status_code, 401)

    def test_the_use_is_recorded_on_the_device(self):
        device, token = self.device()
        self.push(token)
        device.refresh_from_db()
        self.assertIsNotNone(device.last_used_at)

    @override_settings(INGEST_TOKEN="shared-secret")
    def test_the_shared_token_still_works_for_now(self):
        self.assertEqual(self.push("shared-secret").status_code, 200)
        self.assertEqual(self.push("wrong").status_code, 401)

    @override_settings(INGEST_TOKEN="")
    def test_without_any_token_ingest_stays_switched_off(self):
        self.assertEqual(self.push("anything").status_code, 403)
