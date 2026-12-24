"""CL-28 (BUG-57): trips go around planned suspensions instead of riding the part of a line with no trains.

The planner tests use the bundled 2017 subway timetable with no live data, so answers are deterministic.
The 1 train's GTFS stops 116 (125 St) to 110 (191 St) are the suspended stretch in these tests.
"""
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from myapp import planned, planner, router, timetable
from myapp import transit as tr
from myapp.test_lines import make_alert, ts

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
SATURDAY_11 = datetime(2017, 7, 15, 11, 0, tzinfo=NY)
WASHINGTON_HEIGHTS_168 = (40.8406, -73.9401)  # Broadway at W 168 St: the 1 and the A/C both stop here
ONE_GTFS_125_TO_191 = ["116", "115", "114", "113", "112", "111", "110"]


def station_ids(gtfs_ids):
    index = planned._stop_index()
    return frozenset(index[g][0] for g in gtfs_ids)


def rides(option):
    return [leg for leg in option["legs"] if leg["kind"] == "ride"]


def stops_ridden(option, route):
    out = set()
    for leg in rides(option):
        if leg["route"] == route:
            out |= {leg["from"]["id"], leg["to"]["id"]} | {s["id"] for s in leg.get("stops", [])}
    return out


class RouterTests(SimpleTestCase):
    """The scan: a closed station on a line ends the ride before it, and no ride starts there."""

    def network(self, live=False):
        line = router.Route("X", "N", ["a", "b", "c", "d"], [0, 120, 240, 360], [36000], live=live)
        return [line], router.index_routes([line])

    def test_no_ride_through_a_closed_station(self):
        routes, serving = self.network()
        options = router.Options(closed_stops={"X": frozenset({"c"})})
        self.assertEqual(router.raptor(routes, serving, {}, [("a", 0)], {"d": 0}, 35000, options), [])
        reached = router.raptor(routes, serving, {}, [("a", 0)], {"b": 0}, 35000, options)
        self.assertEqual(reached[0]["arrive"], 36120)  # before the closed stretch is fine

    def test_no_ride_from_or_to_a_closed_station(self):
        routes, serving = self.network()
        options = router.Options(closed_stops={"X": frozenset({"a", "d"})})
        self.assertEqual(router.raptor(routes, serving, {}, [("a", 0)], {"b": 0}, 35000, options), [])
        self.assertEqual(router.raptor(routes, serving, {}, [("b", 0)], {"d": 0}, 35000, options), [])
        self.assertTrue(router.raptor(routes, serving, {}, [("b", 0)], {"c": 0}, 35000, options))

    def test_other_lines_and_live_trains_are_untouched(self):
        routes, serving = self.network()
        self.assertTrue(router.raptor(routes, serving, {}, [("a", 0)], {"d": 0}, 35000,
                                      router.Options(closed_stops={"Y": frozenset({"c"})})))
        live, serving = self.network(live=True)  # a train in the live feed really runs where it says
        self.assertTrue(router.raptor(live, serving, {}, [("a", 0)], {"d": 0}, 35000,
                                      router.Options(closed_stops={"X": frozenset({"c"})})))


class PlannerTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        stations = tr._stations()
        cls.times_sq = next(s for s, v in stations.items() if v["name"] == "Times Sq-42 St" and "1" in v["lines"])
        cls.closed = station_ids(ONE_GTFS_125_TO_191)

    def plan(self, suspensions=None, **kw):
        kw.setdefault("start", self.times_sq)
        kw.setdefault("goal_point", WASHINGTON_HEIGHTS_168)
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "_blocked_stations", return_value=(set(), True)):
            return planner.plan_timed(depart=SATURDAY_11, live=False, table=self.table, suspensions=suspensions, **kw)

    def test_without_planned_work_the_1_goes_straight_there(self):
        options = self.plan()["options"]
        self.assertIn(["1"], [[leg["route"] for leg in rides(o)] for o in options])

    def test_no_option_rides_the_suspended_part_of_the_1(self):
        options = self.plan({"segments": {"1": self.closed}})["options"]
        self.assertTrue(options)
        for option in options:
            self.assertFalse(stops_ridden(option, "1") & self.closed, [leg["route"] for leg in rides(option)])
        self.assertTrue(any("A" in {leg["route"] for leg in rides(o)} or "C" in {leg["route"] for leg in rides(o)}
                            for o in options))  # the 8 Av line instead

    def test_a_whole_line_suspension_closes_the_line(self):
        options = self.plan({"lines": {"1"}})["options"]
        self.assertTrue(options)
        self.assertFalse(any(leg["route"] == "1" for o in options for leg in rides(o)))

    def test_when_only_the_suspended_line_goes_there_the_trip_is_still_shown(self):
        # From 157 St to 191 St: the 1 is the only line; the suspension's alert is on the option (planned.annotate_trip).
        stations = tr._stations()
        start = next(s for s, v in stations.items() if v["name"] == "157 St")
        goal = next(s for s, v in stations.items() if v["name"] == "191 St")
        options = self.plan({"segments": {"1": self.closed}}, start=start, goal_point=None, goal=goal)["options"]
        self.assertTrue(options)

    def test_arrive_by_keeps_off_the_suspended_part_too(self):
        options = self.plan({"segments": {"1": self.closed}}, arrive_by=SATURDAY_11 + timedelta(hours=1))
        for option in options["options"]:
            self.assertFalse(stops_ridden(option, "1") & self.closed)


class TypicalTimesTests(SimpleTestCase):
    """CL-33: the typical-times planner (no timetable yet, e.g. right after a wake) keeps off them too."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        stations = tr._stations()
        cls.times_sq = next(s for s, v in stations.items() if v["name"] == "Times Sq-42 St" and "1" in v["lines"])
        cls.closed = station_ids(ONE_GTFS_125_TO_191)

    def plan(self, suspensions=None, **kw):
        kw.setdefault("start", self.times_sq)
        kw.setdefault("goal_point", WASHINGTON_HEIGHTS_168)
        return tr.plan_trip(suspensions=suspensions, **kw)

    def test_without_planned_work_the_1_is_offered(self):
        options = self.plan()["options"]
        self.assertTrue(any(stops_ridden(o, "1") & self.closed for o in options))

    def test_no_option_rides_the_suspended_part_of_the_1(self):
        options = self.plan({"segments": {"1": self.closed}})["options"]
        self.assertTrue(options)
        for option in options:
            self.assertFalse(stops_ridden(option, "1") & self.closed, [leg["route"] for leg in rides(option)])

    def test_the_1_still_runs_outside_the_suspended_part(self):
        # Times Sq to 79 St (the 1 only) is far from the closed stretch.
        stations = tr._stations()
        goal = next(s for s, v in stations.items() if v["name"] == "79 St" and "1" in v["lines"])
        options = self.plan({"segments": {"1": self.closed}}, goal_point=None, goal=goal)["options"]
        self.assertIn(["1"], [[leg["route"] for leg in rides(o)] for o in options])

    def test_a_whole_line_suspension_closes_the_line(self):
        options = self.plan({"lines": {"1"}})["options"]
        self.assertTrue(options)
        self.assertFalse(any(leg["route"] == "1" for o in options for leg in rides(o)))

    def test_when_only_the_suspended_line_goes_there_the_trip_is_still_shown(self):
        stations = tr._stations()
        start = next(s for s, v in stations.items() if v["name"] == "157 St")
        goal = next(s for s, v in stations.items() if v["name"] == "191 St")
        self.assertTrue(self.plan({"segments": {"1": self.closed}}, start=start, goal_point=None, goal=goal)["options"])


class SuspensionsAtTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        self.window = [(ts(self.now - timedelta(hours=1)), ts(self.now + timedelta(hours=5)))]

    def test_a_part_suspension_closes_the_stations_it_names_on_its_lines(self):
        make_alert("p", "Planned - Part Suspended", "No [1] trains between 125 St and 191 St", ["1"], self.window,
                   stops=ONE_GTFS_125_TO_191)
        found = planned.suspensions_at(self.now)
        self.assertEqual(found["segments"], {"1": station_ids(ONE_GTFS_125_TO_191)})
        self.assertEqual(found["lines"], set())
        self.assertEqual([a["id"] for a in found["alerts"]], ["p"])

    def test_a_whole_line_suspension_without_stations_closes_the_line(self):
        make_alert("w", "Planned - Suspended", "No [B] trains", ["B"], self.window)
        self.assertEqual(planned.suspensions_at(self.now)["lines"], {"B"})

    def test_a_part_suspension_that_names_no_station_closes_nothing(self):
        make_alert("u", "Planned - Part Suspended", "No [1] trains somewhere", ["1"], self.window)
        found = planned.suspensions_at(self.now)
        self.assertEqual((found["segments"], found["lines"], found["alerts"]), ({}, set(), []))

    def test_a_suspension_whose_stops_are_all_unknown_closes_nothing(self):
        # CL-28b: stops given but none in the station index (a data mismatch) must not close the whole line.
        make_alert("x", "Planned - Suspended", "No [1] trains between two stations", ["1"], self.window, stops=["Z98", "Z99"])
        found = planned.suspensions_at(self.now)
        self.assertEqual((found["segments"], found["lines"], found["alerts"]), ({}, set(), []))

    def test_unknown_stops_beside_known_ones_are_ignored(self):
        make_alert("m", "Planned - Part Suspended", "No [1] trains", ["1"], self.window, stops=["113", "Z99"])
        self.assertEqual(planned.suspensions_at(self.now)["segments"], {"1": station_ids(["113"])})

    def test_other_kinds_and_other_times_close_nothing(self):
        make_alert("s", "Planned - Stops Skipped", "[1] trains skip 157 St", ["1"], self.window, stops=["113"])
        make_alert("later", "Planned - Part Suspended", "next weekend", ["1"],
                   [(ts(self.now + timedelta(days=6)), ts(self.now + timedelta(days=7)))], stops=["113"])
        found = planned.suspensions_at(self.now)
        self.assertEqual((found["segments"], found["lines"]), ({}, set()))
        self.assertEqual(planned.suspensions_at(self.now + timedelta(days=6, hours=1))["segments"],
                         {"1": station_ids(["113"])})

    def test_an_unplanned_suspension_counts_now_but_not_tomorrow(self):
        open_ended = [(ts(self.now - timedelta(minutes=10)), None)]
        make_alert("now", "Part Suspended", "No [1] trains between 157 St and 168 St", ["1"], open_ended, stops=["113", "112"])
        self.assertIn("1", planned.suspensions_at(self.now)["segments"])
        self.assertEqual(planned.suspensions_at(self.now + timedelta(days=1))["segments"], {})

    def test_trip_api_plans_with_the_suspensions_for_the_trip_time(self):
        make_alert("p", "Planned - Part Suspended", "No [1] trains", ["1"], self.window, stops=ONE_GTFS_125_TO_191)
        with patch.object(planner, "plan_timed", return_value={"options": [], "timed": True, "no_service": True}) as plan:
            self.client.get("/api/trip/", {"from": "317", "to": "302"})
        self.assertEqual(plan.call_args.kwargs["suspensions"]["segments"], {"1": station_ids(ONE_GTFS_125_TO_191)})

    def test_trip_api_typical_times_plan_with_the_suspensions_too(self):
        make_alert("p", "Planned - Part Suspended", "No [1] trains", ["1"], self.window, stops=ONE_GTFS_125_TO_191)
        with patch.object(planner, "plan_timed", return_value=None), \
                patch.object(tr, "plan_trip", wraps=tr.plan_trip) as typical:
            response = self.client.get("/api/trip/", {"from": "317", "to": "302"})
        self.assertEqual(response.json()["basis"], "typical")
        self.assertEqual(typical.call_args.kwargs["suspensions"]["segments"], {"1": station_ids(ONE_GTFS_125_TO_191)})
