from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework.test import APIRequestFactory

from .roles import ADMIN, OPERATOR, VIEWER, RoleAllowed, role_of, set_role

User = get_user_model()
PASSWORD = "Str0ng-pass-phrase-77"


def make(name, role):
    user = User.objects.create_user(name, password=PASSWORD)
    set_role(user, role)
    return user


class UserScreenTests(TestCase):
    def setUp(self):
        self.admin = make("boss", ADMIN)
        self.client.force_login(self.admin)

    def test_admin_creates_a_user_with_a_role(self):
        response = self.client.post(reverse("user-add"), {
            "username": "clerk", "password1": PASSWORD, "password2": PASSWORD, "role": OPERATOR})
        self.assertRedirects(response, reverse("users"))
        self.assertEqual(role_of(User.objects.get(username="clerk")), OPERATOR)

    def test_operator_cannot_open_user_pages(self):
        self.client.force_login(make("op", OPERATOR))
        for name in ("users", "user-add"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 403, name)

    def test_admin_changes_a_role(self):
        clerk = make("clerk", OPERATOR)
        self.client.post(reverse("user-edit", args=[clerk.pk]), {"role": VIEWER, "is_active": "on"})
        self.assertEqual(role_of(User.objects.get(pk=clerk.pk)), VIEWER)

    def test_admin_can_deactivate_another_user(self):
        clerk = make("clerk", OPERATOR)
        self.client.post(reverse("user-edit", args=[clerk.pk]), {"role": OPERATOR})
        self.assertFalse(User.objects.get(pk=clerk.pk).is_active)

    def test_admin_cannot_lower_own_role(self):
        self.client.post(reverse("user-edit", args=[self.admin.pk]), {"role": VIEWER, "is_active": "on"})
        self.assertEqual(role_of(User.objects.get(pk=self.admin.pk)), ADMIN)

    def test_admin_cannot_deactivate_self(self):
        self.client.post(reverse("user-edit", args=[self.admin.pk]), {"role": ADMIN})
        self.assertTrue(User.objects.get(pk=self.admin.pk).is_active)

    def test_superuser_is_not_editable_here(self):
        root = User.objects.create_superuser("root", password=PASSWORD)
        self.assertEqual(self.client.get(reverse("user-edit", args=[root.pk])).status_code, 404)


class ApiPermissionTests(TestCase):
    def test_viewers_read_only_operators_write(self):
        factory = APIRequestFactory()
        cases = [(VIEWER, True, False), (OPERATOR, True, True), (ADMIN, True, True)]
        for role, can_get, can_post in cases:
            user = make(f"api-{role}", role)
            for method, expected in (("get", can_get), ("post", can_post)):
                request = getattr(factory, method)("/x/")
                request.user = user
                self.assertEqual(RoleAllowed().has_permission(request, None), expected, (role, method))