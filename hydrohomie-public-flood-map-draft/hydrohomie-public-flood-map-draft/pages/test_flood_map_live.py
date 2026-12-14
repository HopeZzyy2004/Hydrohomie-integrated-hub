from django.test import TestCase

from pages.pwa import CSP as APP_CSP


class FloodMapLiveTests(TestCase):
    def test_page_has_the_live_map(self):
        response = self.client.get("/flood-map/")
        self.assertEqual(response.status_code, 200)
        html = response.content.decode()
        self.assertIn('id="live-map"', html)
        self.assertIn("/app/vendor/leaflet/leaflet.js", html)
        self.assertIn("js/flood-map.js", html)
        self.assertNotIn("unpkg", html)

    def test_map_pictures_are_allowed_on_the_map_page_only(self):
        csp = self.client.get("/flood-map/")["Content-Security-Policy"]
        self.assertIn("https://tile.openstreetmap.org", csp)
        self.assertIn("script-src 'self'", csp)
        self.assertNotIn("unsafe-inline", csp)
        self.assertNotIn("openstreetmap", self.client.get("/faq/")["Content-Security-Policy"])

    def test_app_allows_both_tile_address_styles(self):
        self.assertIn("https://tile.openstreetmap.org", APP_CSP)
        self.assertIn("https://*.tile.openstreetmap.org", APP_CSP)
