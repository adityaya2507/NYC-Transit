"""Subway ride detail (T1): express or local, worked out from the published stopping patterns."""
from datetime import datetime
from pathlib import Path

from django.test import SimpleTestCase

from myapp import planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
W96, CHAMBERS = "310", "327"  # 96 St and Chambers St on the 1/2/3
LEX_125, UNION_SQ_456 = "392", "406"


def rides(option):
    return [leg for leg in option["legs"] if leg["kind"] == "ride"]


class ServiceTypeTests(SimpleTestCase):
    def test_broadway_express_and_local(self):
        r = tr.plan_trip(start=W96, goal=CHAMBERS)
        by_route = {leg["route"]: leg["service"] for o in r["options"] for leg in rides(o)}
        self.assertEqual(by_route["2"]["type"], "express")
        self.assertGreaterEqual(by_route["2"]["skips"], 10)
        self.assertIn("1", by_route["2"]["local"])
        self.assertEqual(by_route["1"], {"type": "local"})

    def test_lexington_express(self):
        stops = [leg for o in tr.plan_trip(start=LEX_125, goal=UNION_SQ_456)["options"] for leg in rides(o)]
        express = [leg for leg in stops if leg["route"] in ("4", "5")]
        self.assertTrue(express)
        self.assertEqual(express[0]["service"]["type"], "express")
        self.assertIn("6", express[0]["service"]["local"])

    def test_nothing_is_claimed_without_a_parallel_service(self):
        g = tr.lines()["G"][0]["stops"]
        self.assertIsNone(tr.service_type("G", tr._ordered(tr.lines()["G"][0], g[2], g[6]), g[2:7]))
        self.assertIsNone(tr.service_type("G", "N", g[:1]))
        self.assertIsNone(tr.service_type("LIRR-1", "N", ["a", "b"]))

    def test_the_timed_planner_uses_the_trains_actual_stops(self):
        table = timetable.Timetable(timetable._read(FIXTURE))
        midday = planner.plan_timed(start=W96, goal=CHAMBERS, table=table, live=False,
                                    depart=datetime(2017, 7, 12, 12, 0, tzinfo=NY))
        by_route = {leg["route"]: leg.get("service") for o in midday["options"] for leg in rides(o)}
        self.assertTrue(any(s and s["type"] == "express" for r, s in by_route.items() if r in ("2", "3")), by_route)
        night = planner.plan_timed(start=W96, goal=CHAMBERS, table=table, live=False,
                                   depart=datetime(2017, 7, 13, 3, 0, tzinfo=NY))
        for option in night["options"]:
            for leg in rides(option):
                if leg["route"] == "2":  # the 2 runs local overnight: it must not be called express
                    self.assertNotEqual((leg.get("service") or {}).get("type"), "express", [s["name"] for s in leg["stops"]])
