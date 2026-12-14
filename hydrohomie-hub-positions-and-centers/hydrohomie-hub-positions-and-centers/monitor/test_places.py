from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import EvacuationCenterForm, NodePublicForm
from .models import EvacuationCenter, SensorNode
from .places import PathError, clean_path, clean_phone, parse_path
from .publisher import build_snapshot
from .roles import OPERATOR, VIEWER, set_role


class PathHelperTests(SimpleTestCase):
    def test_lines_with_commas_or_spaces_are_accepted(self):
        self.assertEqual(parse_path("8.4801, 124.6503\n8.4805 124.6511\n\n"),
                         [[8.4801, 124.6503], [8.4805, 124.6511]])
        self.assertEqual(parse_path(""), [])

    def test_bad_lines_are_rejected(self):
        for text in ("1,2,3", "a,b", "95,10", "8.1,124.1", "\n".join(["8.1, 124.1"] * 31)):
            with self.assertRaises(PathError, msg=text):
                parse_path(text)

    def test_stored_paths_are_rechecked_before_sending(self):
        self.assertEqual(clean_path([[1, 2], [3, 4]]), [[1.0, 2.0], [3.0, 4.0]])
        for bad in ("x", [[1, 2]], [[1, 2, 3], [4, 5]], [[1, 2], [999, 5]], [[True, 2], [3, 4]], None):
            self.assertEqual(clean_path(bad), [], bad)

    def test_phone_text_is_limited(self):
        self.assertEqual(clean_phone("+63 917 123 4567"), "+63 917 123 4567")
        self.assertEqual(clean_phone("<script>"), "")


class SnapshotPlaceTests(TestCase):
    def setUp(self):
        self.node = SensorNode.objects.create(node_id="Z1", name="Zone 1", is_public=True,
                                              last_seen=timezone.now(), location="behind the secret mill")

    def zone(self):
        return build_snapshot()["zones"][0]

    def test_zone_without_a_position_sends_no_coordinates(self):
        zone = self.zone()
        self.assertNotIn("lat", zone)
        self.assertNotIn("path", zone)

    def test_zone_with_a_position_and_path(self):
        SensorNode.objects.filter(pk=self.node.pk).update(
            latitude=8.4801, longitude=124.6503, road_path=[[8.4801, 124.6503], [8.4805, 124.6511]])
        zone = self.zone()
        self.assertEqual((zone["lat"], zone["lng"]), (8.4801, 124.6503))
        self.assertEqual(zone["path"], [[8.4801, 124.6503], [8.4805, 124.6511]])

    def test_a_bad_stored_path_is_left_out_but_the_position_is_kept(self):
        SensorNode.objects.filter(pk=self.node.pk).update(
            latitude=8.4801, longitude=124.6503, road_path=[[1, 2, 3], "x"])
        zone = self.zone()
        self.assertEqual(zone["lat"], 8.4801)
        self.assertNotIn("path", zone)

    def test_only_public_centers_are_sent_and_values_are_made_safe(self):
        EvacuationCenter.objects.create(name="Gym", address="Purok 1", latitude=8.5, longitude=124.6,
                                        capacity=100, occupied=250, phone="<script>")
        EvacuationCenter.objects.create(name="Draft", latitude=8.5, longitude=124.6, is_public=False)
        centers = build_snapshot()["centers"]
        self.assertEqual(len(centers), 1)
        center = centers[0]
        self.assertTrue(center["id"].startswith("center-"))
        self.assertEqual((center["name"], center["capacity"], center["occupied"], center["phone"]),
                         ("Gym", 100, 100, ""))
        self.assertTrue(center["open"])

    def test_centers_are_replaced_on_the_public_site(self):
        self.assertIn("centers", build_snapshot()["replace"])
        self.assertEqual(build_snapshot()["centers"], [])

    def test_the_private_location_text_is_never_sent(self):
        SensorNode.objects.filter(pk=self.node.pk).update(latitude=8.4801, longitude=124.6503)
        self.assertNotIn("secret mill", str(build_snapshot()))


class NodePublicFormTests(TestCase):
    def setUp(self):
        self.node = SensorNode.objects.create(node_id="Z1", name="Zone 1")

    def form(self, **extra):
        data = {"is_public": "on", "public_name": "", "sensor_height_cm": "200",
                "latitude": "8.4801", "longitude": "124.6503", "road_path_text": ""}
        data.update(extra)
        return NodePublicForm(data, instance=self.node)

    def test_position_and_path_are_saved(self):
        form = self.form(road_path_text="8.4801, 124.6503\n8.4805, 124.6511")
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.node.refresh_from_db()
        self.assertEqual((self.node.latitude, self.node.longitude), (8.4801, 124.6503))
        self.assertEqual(self.node.road_path, [[8.4801, 124.6503], [8.4805, 124.6511]])

    def test_position_is_optional(self):
        form = self.form(latitude="", longitude="")
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.node.refresh_from_db()
        self.assertEqual((self.node.latitude, self.node.road_path), (None, []))

    def test_bad_positions_are_rejected(self):
        for extra in ({"longitude": ""}, {"latitude": ""}, {"latitude": "123"}, {"longitude": "181"},
                      {"latitude": "abc"}):
            self.assertFalse(self.form(**extra).is_valid(), extra)

    def test_bad_paths_are_rejected(self):
        many = "\n".join(f"8.{i:03d}, 124.{i:03d}" for i in range(31))
        for text in ("1,2,3", "8.1, 124.1", many):
            self.assertIn("road_path_text", self.form(road_path_text=text).errors, text)
        form = self.form(latitude="", longitude="", road_path_text="8.1, 124.1\n8.2, 124.2")
        self.assertIn("road_path_text", form.errors)

    def test_the_saved_path_is_shown_again_when_editing(self):
        SensorNode.objects.filter(pk=self.node.pk).update(
            latitude=8.4801, longitude=124.6503, road_path=[[8.4801, 124.6503], [8.4805, 124.6511]])
        self.node.refresh_from_db()
        form = NodePublicForm(instance=self.node)
        self.assertEqual(form.fields["road_path_text"].initial, "8.4801, 124.6503\n8.4805, 124.6511")


class EvacuationCenterFormTests(TestCase):
    def data(self, **extra):
        data = {"name": "Gym", "address": "", "latitude": "8.5", "longitude": "124.6",
                "capacity": "100", "occupied": "5", "is_open": "on", "phone": "+63 917 123 4567",
                "is_public": "on"}
        data.update(extra)
        return data

    def test_a_good_center_is_valid(self):
        form = EvacuationCenterForm(self.data())
        self.assertTrue(form.is_valid(), form.errors)

    def test_bad_values_are_rejected(self):
        for extra in ({"occupied": "101"}, {"phone": "<b>"}, {"latitude": "99.5"}, {"longitude": "200"},
                      {"capacity": "0"}, {"capacity": "100001"}, {"name": ""}, {"latitude": ""}):
            self.assertFalse(EvacuationCenterForm(self.data(**extra)).is_valid(), extra)


class CenterPageTests(TestCase):
    def setUp(self):
        user = get_user_model().objects.create_user("official", password="x-pass-123")
        set_role(user, OPERATOR)
        viewer = get_user_model().objects.create_user("watcher", password="x-pass-123")
        set_role(viewer, VIEWER)

    def login(self, name="official"):
        self.client.login(username=name, password="x-pass-123")

    def test_everything_requires_login(self):
        for url in (reverse("centers"), reverse("center-add")):
            self.assertEqual(self.client.get(url).status_code, 302, url)

    def test_a_viewer_is_refused(self):
        self.login("watcher")
        self.assertEqual(self.client.get(reverse("centers")).status_code, 403)

    def test_an_operator_can_add_edit_and_delete(self):
        self.login()
        data = {"name": "Gym", "address": "Purok 1", "latitude": "8.5", "longitude": "124.6",
                "capacity": "100", "occupied": "5", "is_open": "on", "phone": "", "is_public": "on"}
        self.assertRedirects(self.client.post(reverse("center-add"), data), reverse("centers"))
        center = EvacuationCenter.objects.get()
        data["occupied"] = "40"
        self.assertRedirects(self.client.post(reverse("center-edit", args=[center.pk]), data), reverse("centers"))
        center.refresh_from_db()
        self.assertEqual(center.occupied, 40)
        self.assertRedirects(self.client.post(reverse("center-delete", args=[center.pk])), reverse("centers"))
        self.assertEqual(EvacuationCenter.objects.count(), 0)

    def test_the_menu_links_to_the_page(self):
        self.login()
        response = self.client.get(reverse("centers"))
        self.assertContains(response, 'href="%s"' % reverse("centers"))
