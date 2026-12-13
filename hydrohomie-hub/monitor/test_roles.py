from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import SensorNode
from .roles import ADMIN, OPERATOR, VIEWER, set_role

User = get_user_model()

VIEWER_PAGES = ["dashboard"]
OPERATOR_PAGES = ["thresholds", "threshold-add", "announcements", "announcement-add",
                  "residents", "resident-add", "sms-log", "public-site", "nodes"]
ADMIN_PAGES = ["node-add", "system-status", "control-settings"]


def user_with(role):
    user, created = User.objects.get_or_create(username=f"u-{role}")
    if created:
        user.set_password("x-pass-123-long")
        user.save()
    set_role(user, role)
    return user


class RoleAccessTests(TestCase):
    def status(self, role, name):
        self.client.force_login(user_with(role))
        return self.client.get(reverse(name)).status_code

    def test_viewer_sees_only_the_dashboard(self):
        for name in VIEWER_PAGES:
            self.assertEqual(self.status(VIEWER, name), 200, name)
        for name in OPERATOR_PAGES + ADMIN_PAGES:
            self.assertEqual(self.status(VIEWER, name), 403, name)

    def test_operator_cannot_reach_admin_pages(self):
        for name in VIEWER_PAGES + OPERATOR_PAGES:
            self.assertEqual(self.status(OPERATOR, name), 200, name)
        for name in ADMIN_PAGES:
            self.assertEqual(self.status(OPERATOR, name), 403, name)

    def test_admin_reaches_everything(self):
        for name in VIEWER_PAGES + OPERATOR_PAGES + ADMIN_PAGES:
            self.assertEqual(self.status(ADMIN, name), 200, name)

    def test_anonymous_is_sent_to_login(self):
        for name in VIEWER_PAGES + OPERATOR_PAGES + ADMIN_PAGES:
            response = self.client.get(reverse(name))
            self.assertEqual(response.status_code, 302, name)
            self.assertIn("/accounts/login/", response["Location"], name)

    def test_operator_cannot_edit_a_node(self):
        node = SensorNode.objects.create(node_id="Z1", name="Zone")
        self.client.force_login(user_with(OPERATOR))
        self.assertEqual(self.client.get(reverse("node-edit", args=[node.pk])).status_code, 403)

    def test_viewer_cannot_use_send_now(self):
        self.client.force_login(user_with(VIEWER))
        self.assertEqual(self.client.post(reverse("public-site-send")).status_code, 403)

    def test_account_without_a_group_has_no_access(self):
        user = User.objects.create_user("legacy", password="x-pass-123-long")
        self.client.force_login(user)
        for name in ("dashboard", "thresholds", "node-add"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)