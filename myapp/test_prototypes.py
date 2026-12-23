"""IN-11: prototypes are off unless asked for, and the MapLibre page keeps its own strict CSP."""
from django.test import SimpleTestCase, override_settings

from myapp import prototypes


class PrototypeTests(SimpleTestCase):
    @override_settings(PROTOTYPES=False)
    def test_off_by_default_in_production(self):
        self.assertEqual(self.client.get("/prototype/maplibre/", HTTP_HOST="localhost").status_code, 404)

    @override_settings(PROTOTYPES=True)
    def test_on_when_asked_with_its_own_csp(self):
        response = self.client.get("/prototype/maplibre/", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        csp = response["Content-Security-Policy"]
        self.assertIn("connect-src 'self' https://tiles.openfreemap.org", csp)
        self.assertIn("worker-src 'self' blob:", csp)
        self.assertNotIn("unsafe-eval", csp)
        self.assertEqual(response["X-Robots-Tag"], "noindex")
        self.assertContains(response, f"maplibre-gl@{prototypes.MAPLIBRE_VERSION}")
        self.assertContains(response, prototypes.STYLE_URL)
        self.assertContains(response, f'integrity="{prototypes.MAPLIBRE_JS_SRI}"')
        self.assertTrue(prototypes.MAPLIBRE_JS_SRI.startswith("sha384-") and prototypes.MAPLIBRE_CSS_SRI.startswith("sha384-"))
