"""Only flag missing bus data when it could explain a long walk."""
from unittest.mock import patch

from django.test import TestCase


class CompareRoutesTests(TestCase):
    @patch("myapp.planner.plan_timed")
    @patch("myapp.buses.status")
    def test_long_walk_with_and_without_bus_data(self, status, plan):
        for ready, avoid, metres, warn in (
            (False, "", 6200, True), (True, "", 6200, False),
            (False, "bus", 6200, False), (False, "", 350, False),
        ):
            with self.subTest(ready=ready, avoid=avoid, metres=metres):
                status.return_value = {"ready": ready}
                plan.return_value = {"options": [{"legs": [], "walk_m": metres}]}
                data = self.client.get("/api/trip/", {
                    "lat": 40.733, "lon": -73.7165, "to": "334", "avoid": avoid,
                }).json()
                self.assertEqual(data.get("bus_pending", False), warn)
