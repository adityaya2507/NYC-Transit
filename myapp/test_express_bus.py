"""IN-10: express buses (BM, BxM, QM, SIM, X) in trip planning, priced at the express fare, with a
regular-fare choice kept beside them. Same harness as test_routing_matrix (2017 subway timetable,
bundled bus schedule, no live data)."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, fares, planner, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
SI_MALL = (40.5822, -74.1686)
TIMES_SQ = (40.7580, -73.9855)


def rides(option):
    return [leg for leg in option["legs"] if leg["kind"] == "ride"]


def uses_express(option):
    return any(leg.get("mode") == "bus" and buses.is_express(leg["route"]) for leg in rides(option))


class ExpressBusTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        buses.current(wait_seconds=60)

    def plan(self, a, b, **kw):
        when = datetime(2017, 7, 12, 7, 30, tzinfo=NY)  # a Wednesday, morning rush
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(location=a, goal_point=b, start_name="a", goal_name="b", depart=when, live=False,
                                      table=self.table, **kw)

    def test_staten_island_to_midtown_offers_an_express_bus_and_a_regular_fare_trip(self):
        options = self.plan(SI_MALL, TIMES_SQ)["options"]
        express = [o for o in options if uses_express(o)]
        self.assertTrue(express, [o["routes"] for o in options])
        self.assertGreaterEqual(express[0]["fare"]["total"], fares.EXPRESS)
        self.assertTrue(any(not uses_express(o) for o in options), "a regular-fare choice should stay")

    def test_avoiding_buses_avoids_express_buses(self):
        options = self.plan(SI_MALL, TIMES_SQ, avoid=("bus",))["options"]
        self.assertFalse(any(uses_express(o) for o in options))

    def test_express_patterns_have_their_own_quota(self):
        self.assertLess(planner.MAX_EXPRESS_PATTERNS_PER_END, planner.MAX_BUS_PATTERNS_PER_END)
