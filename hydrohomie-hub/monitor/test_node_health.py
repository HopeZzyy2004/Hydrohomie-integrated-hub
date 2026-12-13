from datetime import timedelta
from .roles import OPERATOR, set_role
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .models import SensorNode


class NodeHealthTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("op", password="x-pass-123")
        set_role(user, OPERATOR)
        self.client.force_login(user)
        now = timezone.now()
        SensorNode.objects.create(node_id="N1", name="Fresh", last_seen=now)
        SensorNode.objects.create(node_id="N2", name="Stale", last_seen=now - timedelta(minutes=10))
        SensorNode.objects.create(node_id="N3", name="New")

    def test_each_health_state_is_shown_once(self):
        response = self.client.get(reverse("nodes"))
        self.assertContains(response, ">Online<", count=1)
        self.assertContains(response, ">Offline<", count=1)
        self.assertContains(response, ">Never seen<", count=1)