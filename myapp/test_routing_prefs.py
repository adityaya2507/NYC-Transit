"""Routing preferences (R1): avoid buses / commuter rail / ferries, walk at most N metres.

Planned on the bundled 2017 subway timetable and the bundled bus schedule, so these are real trains
and buses; nothing third-party is called.
"""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase

from myapp import buses, ferry, planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
CLARK_ST = "334"
BELLEROSE = (40.734, -73.717)  # 84-42 250 St, over 2 km from any subway station
ST_GEORGE = "501"
WHITEHALL = "330"
TIMES_SQ_AREA = (40.7570, -73.9870)
UNION_SQ_AREA = (40.7359, -73.9911)


def ride_modes(option):
    return {leg.get("mode") or "subway" for leg in option["legs"] if leg["kind"] == "ride"}


class WalkLimitHelperTests(SimpleTestCase):
    def test_param_is_clamped_and_optional(self):
        self.assertIsNone(tr.max_walk_param(None))
        self.assertIsNone(tr.max_walk_param("abc"))
        self.assertIsNone(tr.max_walk_param("0"))
        self.assertEqual(tr.max_walk_param("50"), 200)
        self.assertEqual(tr.max_walk_param("800"), 800)
        self.assertEqual(tr.max_walk_param("99999"), 3000)

    def test_avoid_param_keeps_known_kinds_only(self):
        self.assertEqual(tr.avoid_param("Bus,rail,plane,"), {"bus", "rail"})
        self.assertEqual(tr.avoid_param(None), set())

    def test_walk_limit_keeps_close_stops_or_the_nearest_few(self):
        points = [("a", 3.0), ("b", 9.0), ("c", 20.0), ("d", 25.0), ("e", 30.0)]
        self.assertEqual(tr.walk_limit(points, None), points)
        limit_min = tr.walk_minutes(0.8)
        self.assertEqual([p for p, m in tr.walk_limit(points, 800)], [p for p, m in points if m <= limit_min])
        far = [("x", 40.0), ("y", 35.0), ("z", 50.0), ("w", 60.0)]
        self.assertEqual(tr.walk_limit(far, 400), far)  # none that close: keep them all, never "no route"
        mixed = [("rail1", 2.0), ("sub1", 30.0), ("sub2", 35.0)]
        self.assertEqual([p for p, _ in tr.walk_limit(mixed, 400)], ["rail1"])
        by_kind = tr.walk_limit(mixed, 400, group=lambda sid: sid.startswith("rail"))
        self.assertEqual([p for p, _ in by_kind], ["rail1", "sub1", "sub2"])  # the subway isn't crowded out
        in_seconds = [(p, m * 60) for p, m in points]
        self.assertEqual(len(tr.walk_limit(in_seconds, 800, seconds=True)), len(tr.walk_limit(points, 800)))

    def test_options_over_the_limit_are_marked_and_go_last(self):
        result = {"options": [{"walk_m": 900, "id": 1}, {"walk_m": 300, "id": 2}, {"walk_m": 500, "id": 3}]}
        tr.mark_walk_limit(result, 600)
        self.assertEqual([o["id"] for o in result["options"]], [2, 3, 1])
        self.assertTrue(result["options"][-1]["over_max_walk"])
        self.assertNotIn("over_max_walk", result["options"][0])
        self.assertEqual(result["max_walk_m"], 600)
        self.assertNotIn("max_walk_unmet", result)
        everything_far = {"options": [{"walk_m": 900}]}
        self.assertTrue(tr.mark_walk_limit(everything_far, 400)["max_walk_unmet"])
        self.assertEqual(tr.mark_walk_limit({"options": []}, None), {"options": []})


class AvoidModesTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        buses.current(wait_seconds=60)

    def plan(self, hour=17, **kw):
        when = datetime(2017, 7, 12, hour, 0, tzinfo=NY)
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(depart=when, live=False, table=self.table, **kw)

    def test_avoid_bus_takes_no_bus_even_far_from_the_subway(self):
        kw = dict(start=CLARK_ST, goal_point=BELLEROSE, goal_name="84-42 250 Street")
        with_bus = self.plan(**kw)["options"]
        self.assertTrue(any("bus" in ride_modes(o) for o in with_bus))
        without = self.plan(avoid={"bus"}, **kw)["options"]
        self.assertTrue(without, "avoiding buses must still give a route (a longer walk)")
        self.assertFalse(any("bus" in ride_modes(o) for o in without))

    def test_avoid_rail_drops_the_lirr_even_when_switched_on(self):
        kw = dict(start=CLARK_ST, goal_point=BELLEROSE, goal_name="84-42 250 Street", modes={"subway", "lirr"})
        on = self.plan(**kw)["options"]
        self.assertTrue(any("lirr" in ride_modes(o) for o in on))
        off = self.plan(avoid={"rail"}, **kw)["options"]
        self.assertTrue(off)
        self.assertFalse(any("lirr" in ride_modes(o) for o in off))

    def test_avoid_ferry_never_rides_the_staten_island_ferry(self):
        normal = self.plan(hour=10, start=ST_GEORGE, goal=WHITEHALL)
        self.assertTrue(any("ferry" in ride_modes(o) for o in normal["options"]))
        avoided = self.plan(hour=10, start=ST_GEORGE, goal=WHITEHALL, avoid={"ferry"})
        for option in (avoided or {}).get("options", []):
            self.assertNotIn(ferry.ROUTE, [leg.get("route") for leg in option["legs"]])

    def test_max_walk_keeps_the_first_and_last_walks_short_when_stops_are_close(self):
        answer = self.plan(hour=12, location=TIMES_SQ_AREA, goal_point=UNION_SQ_AREA, max_walk_m=400)
        self.assertTrue(answer["options"])
        limit = tr.walk_minutes(0.4) + 0.1
        for option in answer["options"]:
            legs = option["legs"]
            if legs[0]["kind"] == "walk":
                self.assertLessEqual(legs[0]["minutes"], limit)
            if legs[-1]["kind"] == "walk":
                self.assertLessEqual(legs[-1]["minutes"], limit)

    def test_max_walk_far_from_the_subway_still_answers(self):
        answer = self.plan(start=CLARK_ST, goal_point=BELLEROSE, goal_name="x", max_walk_m=200, avoid={"bus"})
        self.assertTrue(answer["options"])


class TripApiPreferencesTests(TestCase):
    def test_api_passes_avoid_and_max_walk_and_marks_long_walks(self):
        fake = {"options": [{"walk_m": 1200, "legs": [], "routes": []}, {"walk_m": 200, "legs": [], "routes": []}], "timed": True}
        with patch("myapp.planner.plan_timed", return_value=fake) as planned, \
                patch("myapp.mta.route_statuses", return_value={}):
            data = self.client.get("/api/trip/", {"from": "174", "to": "317", "avoid": "bus,rail,nonsense", "max_walk": "500"}).json()
        kwargs = planned.call_args.kwargs
        self.assertEqual(kwargs["avoid"], {"bus", "rail"})
        self.assertEqual(kwargs["max_walk_m"], 500)
        self.assertNotIn("lirr", kwargs["modes"])
        self.assertEqual(data["avoid"], ["bus", "rail"])
        self.assertEqual(data["max_walk_m"], 500)
        self.assertEqual([o["walk_m"] for o in data["options"]], [200, 1200])
        self.assertTrue(data["options"][1]["over_max_walk"])

    def test_typical_times_fallback_honours_max_walk(self):
        with patch("myapp.planner.plan_timed", return_value=None), patch("myapp.mta.route_statuses", return_value={}):
            data = self.client.get("/api/trip/", {"lat": TIMES_SQ_AREA[0], "lon": TIMES_SQ_AREA[1],
                                                  "to_lat": UNION_SQ_AREA[0], "to_lon": UNION_SQ_AREA[1], "max_walk": "300"}).json()
        self.assertEqual(data["basis"], "typical")
        self.assertEqual(data["max_walk_m"], 300)
        self.assertTrue(data["options"])
