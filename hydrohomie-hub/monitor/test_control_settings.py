import tempfile
from pathlib import Path

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from dotenv import dotenv_values

BASE = {"public_publish_interval": "30", "twilio_from": "", "serial_port": "",
        "public_site_url": "", "twilio_account_sid": ""}


class ControlSettingsTests(TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        override = override_settings(DATA_DIR=Path(self.tmp.name))
        override.enable()
        self.addCleanup(override.disable)
        User = get_user_model()
        self.staff = User.objects.create_user("boss", password="x-pass-123-long", is_staff=True)
        self.plain = User.objects.create_user("official", password="x-pass-123")
        self.env = Path(self.tmp.name) / ".env"
        self.url = reverse("control-settings")

    def post(self, **extra):
        self.client.force_login(self.staff)
        return self.client.post(self.url, {**BASE, **extra})

    def test_requires_staff(self):
        self.assertEqual(self.client.get(self.url).status_code, 302)
        self.client.force_login(self.plain)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_saves_values_and_never_shows_secrets(self):
        response = self.post(public_site_url="https://example.org",
                             public_site_token="tok-secret-123", sms_enabled="on")
        self.assertRedirects(response, self.url)
        saved = dotenv_values(self.env)
        self.assertEqual(saved["PUBLIC_SITE_URL"], "https://example.org")
        self.assertEqual(saved["PUBLIC_SITE_TOKEN"], "tok-secret-123")
        self.assertEqual(saved["SMS_ENABLED"], "True")
        self.assertNotContains(self.client.get(self.url), "tok-secret-123")

    def test_blank_secret_keeps_existing_value(self):
        self.post(public_site_token="keep-me-123")
        self.post(public_site_token="")
        self.assertEqual(dotenv_values(self.env)["PUBLIC_SITE_TOKEN"], "keep-me-123")

    def test_line_break_cannot_inject_another_setting(self):
        response = self.post(public_site_token="abc\nDEBUG=True")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("DEBUG", dotenv_values(self.env))

    def test_plain_http_to_a_remote_site_is_rejected(self):
        response = self.post(public_site_url="http://example.org")
        self.assertContains(response, "https://")