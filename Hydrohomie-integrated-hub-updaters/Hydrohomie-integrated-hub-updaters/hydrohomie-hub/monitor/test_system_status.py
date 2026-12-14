from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse


class SystemStatusTests(TestCase):
    def setUp(self):
        User = get_user_model()
        self.staff = User.objects.create_user("boss", password="x-pass-123-long", is_staff=True)
        self.plain = User.objects.create_user("official", password="x-pass-123")

    def test_anonymous_goes_to_login(self):
        response = self.client.get(reverse("system-status"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response["Location"])

    def test_non_staff_is_forbidden(self):
        self.client.force_login(self.plain)
        self.assertEqual(self.client.get(reverse("system-status")).status_code, 403)

    def test_staff_sees_status_but_no_secrets(self):
        self.client.force_login(self.staff)
        with self.settings(PUBLIC_SITE_TOKEN="public-secret-xyz", TWILIO_AUTH_TOKEN="twilio-secret-xyz"):
            response = self.client.get(reverse("system-status"))
        self.assertContains(response, "System status")
        self.assertNotContains(response, "public-secret-xyz")
        self.assertNotContains(response, "twilio-secret-xyz")