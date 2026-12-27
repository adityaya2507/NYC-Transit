"""Only flag missing bus data when it could explain a long walk."""
from unittest.mock import patch

from django.test import TestCase


class CompareRoutesTests(TestCase):
    @patch("myapp.planner.plan_timed")
    @patch("myapp.buses.status")
    def test_long_walk_with_and_without_bus_data(self, status, plan):
        # Bellerose to Clark St during the outage. The 19-minute walk to Floral
        # Park was hidden by the old 2 km total-distance threshold.
        address = {"lat": 40.733, "lon": -73.7165, "to": "334"}
        reverse = {"from": "334", "to_lat": 40.733, "to_lon": -73.7165}
        walk = {"kind": "walk", "minutes": 19, "to": {"name": "Floral Park"}}
        rail = {"kind": "ride", "mode": "lirr", "route": "LIRR-10"}
        bus = {"kind": "ride", "mode": "bus", "route": "Q43"}
        for query, legs, ready, warn in (
            (address, [walk, rail], False, True),
            (reverse, [rail, walk], False, True),
            (address, [dict(walk, minutes=15), rail], False, True),
            (address, [dict(walk, minutes=14), rail], False, False),
            (address, [rail, walk, rail], False, False),
            (address, [walk, bus], False, False),
            (address, [walk, rail], True, False),
            ({**address, "avoid": "bus"}, [walk, rail], False, False),
        ):
            with self.subTest(query=query, ready=ready, legs=legs):
                status.return_value = {"ready": ready}
                plan.return_value = {"options": [{"legs": legs, "walk_m": 1478, "minutes": 95}]}
                data = self.client.get("/api/trip/", query).json()
                self.assertEqual(data.get("bus_pending", False), warn)
