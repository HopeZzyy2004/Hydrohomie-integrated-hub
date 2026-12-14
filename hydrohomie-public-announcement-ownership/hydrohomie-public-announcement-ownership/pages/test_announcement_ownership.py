import json

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from pages.models import PublicAnnouncement


@override_settings(INGEST_TOKEN="test-token")
class AnnouncementOwnershipTests(TestCase):
    def push(self, **payload):
        body = {"schema": 1, "sent_at": timezone.now().isoformat(timespec="seconds")}
        body.update(payload)
        return self.client.post(reverse("ingest"), data=json.dumps(body),
                                content_type="application/json",
                                HTTP_AUTHORIZATION="Bearer test-token")

    def note(self, ident):
        return {"id": ident, "title": "Hello", "body": "Body",
                "published_at": timezone.now().isoformat(timespec="seconds")}

    def test_replace_only_switches_off_hub_announcements(self):
        PublicAnnouncement.objects.create(external_id="cloud-1", title="Staff note", body="x",
                                          published_at=timezone.now())
        self.assertEqual(self.push(announcements=[self.note("note-1")], replace=["announcements"]).status_code, 200)
        self.assertEqual(self.push(announcements=[], replace=["announcements"]).status_code, 200)
        self.assertFalse(PublicAnnouncement.objects.get(external_id="note-1").is_active)
        self.assertTrue(PublicAnnouncement.objects.get(external_id="cloud-1").is_active)

    def test_the_hub_cannot_use_the_reserved_ids(self):
        PublicAnnouncement.objects.create(external_id="cloud-1", title="Staff note", body="x",
                                          published_at=timezone.now())
        response = self.push(announcements=[self.note("cloud-1")])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(PublicAnnouncement.objects.get(external_id="cloud-1").title, "Staff note")
