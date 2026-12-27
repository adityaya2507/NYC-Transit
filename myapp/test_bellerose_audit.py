"""Named fare boundaries, separate from the frozen CX-26 comparison scores."""
from datetime import timedelta
from django.test import SimpleTestCase

from myapp import fares, transit
from scripts.bellerose_audit import REPORT, REQUEST, summarize


class BelleroseTests(SimpleTestCase):
    def test_reported_interval_is_new_york_local(self):
        self.assertEqual(REQUEST.isoformat(), "2026-12-25T10:23:00-05:00")
        self.assertEqual((REQUEST + timedelta(minutes=REPORT["minutes"])).strftime("%H:%M"),
                         REPORT["arrive"])

    def test_an_inside_change_does_not_charge_for_the_third_ride(self):
        for a, b, route, inside, expected in [
            ("227", "12", "N", True, 3),    # Herald Square
            ("226", "317", "3", False, 6),  # modeled street walk in the pinned network
        ]:
            with self.subTest(route=route):
                self.assertEqual(transit.same_complex(a, b), inside)
                legs = [
                    dict(kind="ride", mode="bus", route="Q43", depart=0),
                    dict(kind="ride", route="F", depart=1770),
                    dict(kind="walk", how="inside" if inside else "outside",
                         **{"from": transit.station(a), "to": transit.station(b)}),
                    dict(kind="ride", route=route, depart=4470),
                ]
                self.assertEqual(fares.trip_fare(legs)["total"], expected)
                self.assertEqual([legs[i]["fare_paid"] for i in (0, 1, 3)], [3, 0, expected - 3])

    def test_detects_a_missing_walk_before_the_final_leg(self):
        ride = {"kind": "ride", "route": "F", "fare_paid": 0, "to": {"id": "235"}}
        walk = {"kind": "walk", "final": True, "from": {"id": "174"}}
        option = dict(legs=[ride, walk], labels=[], fare={"total": 3}, leave_at=0,
                      arrive_at=60, minutes=1, walk_m=60)
        self.assertTrue(summarize(option)["disconnected_final_walk"])
        walk["from"] = {"id": "235", "name": "York St"}
        self.assertFalse(summarize(option)["disconnected_final_walk"])
