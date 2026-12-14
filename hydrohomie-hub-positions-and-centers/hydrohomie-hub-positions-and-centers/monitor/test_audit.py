from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import AuditLog
from .roles import ADMIN, OPERATOR, VIEWER, set_role

User = get_user_model()
PASSWORD = "Str0ng-pass-phrase-77"
RESIDENT = {"full_name": "Test Person", "phone_number": "+639171234567",
            "address": "Purok 1", "receives_sms": "on"}


def make(name, role):
    user = User.objects.create_user(name, password=PASSWORD)
    set_role(user, role)
    return user


class AuditTests(TestCase):
    def test_successful_save_is_recorded_without_form_contents(self):
        self.client.force_login(make("clerk", OPERATOR))
        self.client.post(reverse("resident-add"), RESIDENT)
        entry = AuditLog.objects.get()
        self.assertEqual((entry.username, entry.action), ("clerk", "resident-add"))
        self.assertNotIn("Test Person", str(entry))
        self.assertNotIn("+63917", str(entry))

    def test_invalid_form_is_not_recorded(self):
        self.client.force_login(make("clerk", OPERATOR))
        self.client.post(reverse("resident-add"), {})
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_page_views_and_denied_posts_are_not_recorded(self):
        self.client.force_login(make("watcher", VIEWER))
        self.client.get(reverse("dashboard"))
        self.client.post(reverse("resident-add"), RESIDENT)
        self.assertEqual(AuditLog.objects.count(), 0)

    def test_only_admins_can_read_the_log(self):
        self.client.force_login(make("clerk", OPERATOR))
        self.assertEqual(self.client.get(reverse("audit-log")).status_code, 403)
        self.client.force_login(make("boss", ADMIN))
        self.assertEqual(self.client.get(reverse("audit-log")).status_code, 200)