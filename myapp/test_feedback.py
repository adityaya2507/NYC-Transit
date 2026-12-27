"""Feedback and usage counts (K1): consent for the trip, nothing personal stored, staff-only overview."""
import json
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase

from myapp import feedback, middleware
from myapp.models import DailyCount, Feedback

JOURNEY = {
    "from": {"name": "Home", "lat": 40.712345, "lon": -73.987654}, "to": {"id": "338", "name": "Atlantic Av"},
    "legs": [{"kind": "walk", "from": {"lat": 40.712345, "lon": -73.987654}},
             {"kind": "ride", "route": "2", "from": {"id": "317", "name": "Times Sq"}, "to": {"id": "338", "name": "Atlantic Av"}, "stops": [1, 2, 3]}],
    "basis": "timetable", "secret": "x",
}


class FeedbackTests(TestCase):
    def setUp(self):
        from django.core.cache import cache
        cache.clear()  # rate-limit counters from other tests

    n = 0

    def post(self, body, **extra):
        FeedbackTests.n += 1
        extra.setdefault("REMOTE_ADDR", f"10.0.0.{FeedbackTests.n}")
        return self.client.post("/api/feedback/", json.dumps(body), content_type="application/json", **extra)

    def test_report_without_consent_keeps_no_trip(self):
        r = self.post({"kind": "route", "message": "Sent me the wrong way", "page": "/plan/?from=1&to=2", "lang": "en", "journey": JOURNEY})
        self.assertEqual(r.status_code, 201)
        item = Feedback.objects.get()
        self.assertIsNone(item.journey)
        self.assertEqual(item.page, "/plan/")  # no query string (it can hold trip points)
        self.assertEqual(DailyCount.objects.get(name="feedback_sent").count, 1)

    def test_with_consent_the_trip_is_trimmed_and_rounded(self):
        self.post({"kind": "entrance", "message": "That entrance is closed", "journey": JOURNEY, "consent": True})
        j = Feedback.objects.get().journey
        self.assertEqual(j["from"], {"name": "Home", "lat": 40.712, "lon": -73.988})
        self.assertEqual(j["to"], {"name": "Atlantic Av", "id": "338"})
        self.assertEqual(j["rides"], [{"route": "2", "mode": "subway", "from": {"name": "Times Sq", "id": "317"}, "to": {"name": "Atlantic Av", "id": "338"}}])
        self.assertNotIn("secret", json.dumps(j))

    def test_bad_requests(self):
        self.assertEqual(self.post({"kind": "nonsense", "message": "x"}).status_code, 400)
        self.assertEqual(self.post({"kind": "bug", "message": "   "}).status_code, 400)
        self.assertEqual(self.client.post("/api/feedback/", "not json", content_type="application/json", REMOTE_ADDR="10.1.1.1").status_code, 400)
        self.assertEqual(self.client.get("/api/feedback/").status_code, 405)
        self.assertEqual(self.post({"kind": "bug", "message": "hi"}, HTTP_ORIGIN="https://evil.example").status_code, 403)
        self.assertEqual(self.post({"kind": "bug", "message": "x" * 30000}).status_code, 400)
        self.assertFalse(Feedback.objects.exists())

    @patch.object(middleware, "time")
    def test_rate_limited(self, clock):
        clock.time.return_value = middleware.RATE_WINDOW_SECONDS // 2
        codes = [self.post({"kind": "bug", "message": "hi"}, REMOTE_ADDR="9.9.9.9").status_code for _ in range(7)]
        self.assertEqual(codes.count(201), 5)
        self.assertEqual(codes[-1], 429)


class EventTests(TestCase):
    def test_known_events_are_counted_per_day_only(self):
        for _ in range(3):
            self.assertEqual(self.client.post("/api/event/", '{"name": "trip_ok"}', content_type="application/json").status_code, 204)
        self.assertEqual(self.client.post("/api/event/", '{"name": "lat=40.7"}', content_type="application/json").status_code, 400)
        self.assertEqual(DailyCount.objects.get(name="trip_ok").count, 3)
        self.assertEqual(DailyCount.objects.count(), 1)
        self.assertEqual([f.name for f in DailyCount._meta.fields], ["id", "day", "name", "count"])  # nothing personal


class OverviewTests(TestCase):
    def test_staff_only(self):
        self.assertEqual(self.client.get("/ops/metrics/").status_code, 302)  # to the admin login
        User.objects.create_user("rider", password="pw-12345678")
        self.client.login(username="rider", password="pw-12345678")
        self.assertEqual(self.client.get("/ops/metrics/").status_code, 302)
        User.objects.create_user("ops", password="pw-12345678", is_staff=True)
        self.client.login(username="ops", password="pw-12345678")
        feedback.count("trip_ok"); feedback.count("trip_ok"); feedback.count("trip_error")
        Feedback.objects.create(kind="bus_stop", message="Stop moved")
        r = self.client.get("/ops/metrics/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Cache-Control"], "no-store")
        self.assertContains(r, "33.3%")
        self.assertContains(r, "Stop moved")


class KindsMatchThePageTests(TestCase):
    def test_the_form_offers_exactly_the_server_kinds(self):
        import re
        from pathlib import Path
        js = (Path(__file__).parent / "static/myapp/feedback.js").read_text()
        page_kinds = re.search(r"FEEDBACK_KINDS = \[([^\]]*)\]", js).group(1)
        self.assertEqual(re.findall(r'"(\w+)"', page_kinds), [k for k, _ in Feedback.KINDS])
