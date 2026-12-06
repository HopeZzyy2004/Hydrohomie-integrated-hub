from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

User = get_user_model()
PASSWORD = "Admin123"

@override_settings(
    AUTHENTICATION_BACKENDS=[
        "axes.backends.AxesStandaloneBackend",
        "django.contrib.auth.backends.ModelBackend",
    ],
    AXES_ENABLED=True,
    AXES_FAILURE_LIMIT=3,
)

@override_settings(AXES_FAILURE_LIMIT=3)
class LockoutTests(TestCase):
    def test_account_locks_after_repeated_failures(self):
        User.objects.create_user("op", password=PASSWORD)
        for _ in range(3):
            self.client.post(reverse("login"), {"username": "op", "password": "wrong"})
        response = self.client.post(reverse("login"), {"username": "op", "password": PASSWORD})
        self.assertEqual(response.status_code, 429)


class HeaderAndPasswordTests(TestCase):
    def test_security_headers_present(self):
        response = self.client.get(reverse("login"))
        self.assertIn("default-src 'self'", response["Content-Security-Policy"])
        self.assertEqual(response["X-Frame-Options"], "DENY")

    def test_short_password_is_rejected_at_setup(self):
        response = self.client.post(reverse("setup"), {
            "username": "admin", "password1": "Abc-9xQ-71z", "password2": "Abc-9xQ-71z"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 0)