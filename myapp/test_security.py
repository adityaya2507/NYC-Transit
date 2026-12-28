"""Security and privacy: your-data export / delete, and API rate limits."""
import time
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings

from . import firebase_auth, middleware
from .models import Favorite, PushSubscription
from .test_favorites import CONFIG, auth, fake_verify

URL = "/api/me/"


@override_settings(FIREBASE_WEB_CONFIG=CONFIG)
class MyDataTests(TestCase):
    def setUp(self):
        cache.clear()
        patcher = patch.object(firebase_auth, "verify_id_token", side_effect=fake_verify)
        patcher.start()
        self.addCleanup(patcher.stop)
        for uid in ("alice", "bob"):
            self.client.get("/api/favorites/", **auth(uid))  # first sign-in creates the user
            self.client.post("/api/favorites/", {"kind": "route", "name": "A" if uid == "alice" else "F"},
                             content_type="application/json", **auth(uid))
        alice = get_user_model().objects.get(username="alice")
        PushSubscription.objects.create(user=alice, endpoint="https://push.example.com/" + "x" * 200, p256dh="k", auth="a",
                                        last_statuses={"A": "Good Service"})

    def test_needs_sign_in(self):
        self.assertEqual(self.client.get(URL).status_code, 401)
        self.assertEqual(self.client.delete(URL, HTTP_AUTHORIZATION="Bearer nope").status_code, 401)

    def test_export_is_only_your_own_data(self):
        res = self.client.get(URL, **auth("alice"))
        self.assertEqual(res.status_code, 200)
        self.assertIn("attachment", res["Content-Disposition"])
        data = res.json()
        self.assertEqual(data["account"]["email"], "alice@example.com")
        self.assertEqual([f["name"] for f in data["favorites"]], ["A"])
        self.assertEqual(len(data["alert_devices"]), 1)
        self.assertEqual(data["alert_devices"][0]["lines_watched"], ["A"])
        self.assertLess(len(data["alert_devices"][0]["endpoint"]), 80)  # never the full device address
        self.assertNotIn("p256dh", str(data))
        self.assertIn("feedback", str(data["not_linked_to_your_account"]))

    def test_delete_needs_a_fresh_sign_in(self):
        def stale_verify(token):
            claims = fake_verify(token)
            claims["auth_time"] = time.time() - 3600  # signed in an hour ago
            return claims
        with patch.object(firebase_auth, "verify_id_token", side_effect=stale_verify):
            res = self.client.delete(URL, **auth("alice"))
        self.assertEqual(res.status_code, 401)
        self.assertIn("sign in again", res.json()["error"])
        self.assertTrue(get_user_model().objects.filter(username="alice").exists())

    def test_delete_removes_everything_of_yours_and_nothing_else(self):
        self.assertEqual(self.client.delete(URL, **auth("alice")).status_code, 204)
        self.assertFalse(get_user_model().objects.filter(username="alice").exists())
        self.assertFalse(PushSubscription.objects.exists())
        self.assertEqual(list(Favorite.objects.values_list("name", flat=True)), ["F"])  # bob's is untouched


class RateLimitTests(TestCase):
    def setUp(self):
        cache.clear()

    @patch.object(middleware, "time")
    def test_trip_planner_is_limited_per_visitor(self, clock):
        clock.time.return_value = middleware.RATE_WINDOW_SECONDS // 2
        limit = dict(middleware.RATE_LIMITS)["/api/trip/"]
        with patch("myapp.transit.trip_api.__wrapped__", create=True):
            codes = [self.client.get("/api/trip/", REMOTE_ADDR="1.2.3.4").status_code for _ in range(limit + 1)]
        self.assertNotIn(429, codes[:limit])
        self.assertEqual(codes[-1], 429)
        other = self.client.get("/api/trip/", REMOTE_ADDR="5.6.7.8")
        self.assertNotEqual(other.status_code, 429)  # someone else isn't affected

    def test_health_and_pages_are_never_limited(self):
        # Offline fixture: health reads every live feed, so mock the loaders it
        # touches; this test only asserts the endpoint is never rate-limited.
        # (Unmocked, the seven security tests took 25.94 s with sockets blocked
        # vs 0.174 s mocked - Codex, PR #3 comment 8111492540.)
        not_ready = {"ready": False, "loading": False, "error": None, "patterns": 0}
        with patch("myapp.arrivals.feed_data", side_effect=OSError("offline fixture")), \
                patch("myapp.arrivals.refresh_in_background", return_value=False), \
                patch("myapp.arrivals.feed_age", return_value=None), \
                patch("myapp.timetable.status", return_value=dict(not_ready)), \
                patch("myapp.buses.status", return_value=dict(not_ready)), \
                patch("myapp.lirr.status", return_value=dict(not_ready)), \
                patch("myapp.views.database_health",
                      return_value={"ok": True, "error": None, "provider": "sqlite",
                                    "latency_ms": 0.0, "old_database_configured": False}):
            for _ in range(5):
                self.assertNotEqual(self.client.get("/api/health/").status_code, 429)

    @override_settings(TRUST_PROXY_HEADERS=True)  # as render.yaml sets it in production
    @patch.object(middleware, "time")
    def test_forwarded_header_cannot_dodge_the_limit(self, clock):
        clock.time.return_value = middleware.RATE_WINDOW_SECONDS // 2
        limit = dict(middleware.RATE_LIMITS)["/api/trip/"]
        codes = [self.client.get("/api/trip/", HTTP_X_FORWARDED_FOR=f"10.0.0.{i}, 9.9.9.9").status_code for i in range(limit + 1)]
        self.assertEqual(codes[-1], 429)  # the proxy's (last) address counts, not the spoofable first one
