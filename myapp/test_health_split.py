"""MU-10: public health is cheap and minimal; diagnostics need staff/token auth.

Invariants: the public payload carries only liveness/readiness fields existing
monitors need and does no feed work; detailed diagnostics are authenticated,
rate-limited and briefly cached; CSP report bodies are never republished (count
only) and report URIs are stored/logged without query strings.
"""
import json
import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase

from . import middleware

HEALTH = "/api/health/"
DIAGNOSTICS = "/api/health/diagnostics/"
TOKEN = "test-health-token"


class HealthSplitTests(TestCase):
    def setUp(self):
        cache.clear()
        middleware.RECENT.clear()
        middleware._window.update(start=0.0, count=0)
        self.addCleanup(middleware.RECENT.clear)

    def test_public_health_is_minimal_and_does_no_feed_work(self):
        with patch("myapp.arrivals.feed_data") as feed_data, \
                patch.dict(os.environ, {"RENDER_GIT_COMMIT": "abcdef1234567"}):
            response = self.client.get(HEALTH)
        self.assertEqual(response.status_code, 200)
        feed_data.assert_not_called()
        body = response.json()
        self.assertEqual(set(body), {"ok", "version", "timetable", "buses", "database"})
        self.assertEqual(body["version"], "abcdef1")  # deploy check reads this
        self.assertEqual(set(body["timetable"]), {"ready", "loading"})
        self.assertEqual(set(body["buses"]),
                         {"ready", "loading", "days_left", "expiring", "expired"})
        self.assertEqual(set(body["database"]), {"ok"})
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_diagnostics_need_auth_and_fail_closed_without_a_token(self):
        self.assertEqual(self.client.get(DIAGNOSTICS).status_code, 401)
        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HEALTH_DIAGNOSTICS_TOKEN", None)
            res = self.client.get(DIAGNOSTICS, HTTP_X_HEALTH_TOKEN="anything")
        self.assertEqual(res.status_code, 401)
        with patch.dict(os.environ, {"HEALTH_DIAGNOSTICS_TOKEN": TOKEN}):
            res = self.client.get(DIAGNOSTICS, HTTP_X_HEALTH_TOKEN="wrong")
        self.assertEqual(res.status_code, 401)

    def test_diagnostics_with_token_has_detail_but_no_csp_bodies(self):
        with patch("myapp.arrivals.feed_data", side_effect=OSError("down")), \
                patch.dict(os.environ, {"HEALTH_DIAGNOSTICS_TOKEN": TOKEN}):
            response = self.client.get(DIAGNOSTICS, HTTP_X_HEALTH_TOKEN=TOKEN)
        self.assertEqual(response.status_code, 200)
        body = response.json()
        for key in ("ok", "version", "timetable", "buses", "lirr", "feed_ages",
                    "database", "csp_report_count", "uptime_s"):
            self.assertIn(key, body)
        self.assertNotIn("csp_reports", body)
        self.assertEqual(body["csp_report_count"], 0)
        self.assertIn("provider", body["database"])
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_diagnostics_staff_session_works_non_staff_does_not(self):
        user_model = get_user_model()
        staff = user_model.objects.create_user("op", password="x", is_staff=True)
        plain = user_model.objects.create_user("rider", password="x")
        with patch("myapp.arrivals.feed_data", side_effect=OSError("down")):
            self.client.force_login(plain)
            self.assertEqual(self.client.get(DIAGNOSTICS).status_code, 401)
            self.client.force_login(staff)
            self.assertEqual(self.client.get(DIAGNOSTICS).status_code, 200)

    def test_diagnostics_payload_is_cached_briefly(self):
        with patch("myapp.arrivals.feed_data", side_effect=OSError("down")) as feed_data, \
                patch.dict(os.environ, {"HEALTH_DIAGNOSTICS_TOKEN": TOKEN}):
            self.client.get(DIAGNOSTICS, HTTP_X_HEALTH_TOKEN=TOKEN)
            calls = feed_data.call_count
            self.assertGreater(calls, 0)
            self.client.get(DIAGNOSTICS, HTTP_X_HEALTH_TOKEN=TOKEN)
            self.assertEqual(feed_data.call_count, calls)  # second answer from cache

    def test_diagnostics_has_its_own_coarse_rate_limit(self):
        limit = dict(middleware.RATE_LIMITS)[DIAGNOSTICS]
        codes = [self.client.get(DIAGNOSTICS, REMOTE_ADDR="1.2.3.4").status_code
                 for _ in range(limit + 1)]
        self.assertNotIn(429, codes[:limit])
        self.assertEqual(codes[-1], 429)

    def test_csp_report_uris_are_stripped_and_never_republished(self):
        secret = "from=Home&to=SecretPlace"
        report = {"csp-report": {
            "violated-directive": "img-src",
            "blocked-uri": f"https://evil.example/x.png?{secret}",
            "document-uri": f"https://example.test/plan/?{secret}#frag",
        }}
        res = self.client.post("/api/csp-report/", data=json.dumps(report),
                               content_type="application/csp-report")
        self.assertEqual(res.status_code, 204)
        self.assertEqual(len(middleware.RECENT), 1)
        entry = middleware.RECENT[0]
        self.assertEqual(entry["blocked-uri"], "https://evil.example/x.png")
        self.assertEqual(entry["document-uri"], "https://example.test/plan/")
        self.assertNotIn("SecretPlace", json.dumps(entry))
        # Neither public health nor diagnostics republishes the body.
        self.assertNotIn("SecretPlace", self.client.get(HEALTH).content.decode())
        with patch("myapp.arrivals.feed_data", side_effect=OSError("down")), \
                patch.dict(os.environ, {"HEALTH_DIAGNOSTICS_TOKEN": TOKEN}):
            body = self.client.get(DIAGNOSTICS, HTTP_X_HEALTH_TOKEN=TOKEN).json()
        self.assertEqual(body["csp_report_count"], 1)
        self.assertNotIn("SecretPlace", json.dumps(body))
