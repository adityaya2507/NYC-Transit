"""CL-73: the bus stops searched at a trip's start or end. Before, the nearest 12 within 650 m: at 96 of 110 places the
bus serves more than 12 are that close, so a busy corner of stops could crowd out a quicker route a block further on.
Now every route and direction's nearest stop within 900 m, then the nearest others, 36 in all (docs/cl73-bus-stops)."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
ST_57_F = "224"  # 57 St on the F, as drawn by compare.py (journey 37)
ST_190 = "145"  # 190 St on the A, journey 88


def schedule(routes_at):
    """A stand-in bus schedule: routes_at = {stop: [(route, direction), ...]}."""
    patterns, at_stop = [], {}
    for sid, lines in routes_at.items():
        for route, direction in lines:
            at_stop.setdefault(sid, []).append(len(patterns))
            patterns.append(SimpleNamespace(route=route, dir=direction))
    return SimpleNamespace(patterns=patterns, at_stop=at_stop)


class EndStopsTests(SimpleTestCase):
    def test_a_route_beyond_a_busy_corner_is_kept(self):
        # 40 stops of the B1 within 300 m, then the only B2 stop at 850 m
        routes = {f"s{i}": [("B1", 0)] for i in range(40)} | {"far": [("B2", 0)]}
        found = [(10.0 + i, f"s{i}") for i in range(40)] + [(850.0, "far")]
        chosen = planner._end_stops(schedule(routes), found)
        self.assertIn((850.0, "far"), chosen)
        self.assertEqual(len(chosen), planner.END_STOPS)
        self.assertNotIn((850.0, "far"), found[:12])  # the old rule, the nearest 12, left it out

    def test_each_direction_counts_as_its_own_route(self):
        routes = {f"s{i}": [("B1", 0)] for i in range(40)} | {"other_side": [("B1", 1)]}
        found = [(10.0 + i, f"s{i}") for i in range(40)] + [(600.0, "other_side")]
        self.assertIn((600.0, "other_side"), planner._end_stops(schedule(routes), found))

    def test_nearest_first_and_no_stop_twice(self):
        routes = {"a": [("B1", 0), ("B2", 0)], "b": [("B1", 0)], "c": [("B2", 0)], "d": [("B3", 0)]}
        found = [(50.0, "a"), (60.0, "b"), (70.0, "c"), (800.0, "d")]
        self.assertEqual(planner._end_stops(schedule(routes), found), found)

    def test_never_more_than_the_cap_even_with_more_routes(self):
        routes = {f"s{i}": [(f"B{i}", 0)] for i in range(50)}
        found = [(float(i), f"s{i}") for i in range(50)]
        chosen = planner._end_stops(schedule(routes), found)
        self.assertEqual(chosen, found[:planner.END_STOPS])  # the nearest routes win

    def test_a_stop_with_no_bus_pattern_is_only_a_filler(self):
        routes = {"a": [("B1", 0)], "empty": []}
        found = [(10.0, "empty"), (20.0, "a")]
        self.assertEqual(planner._end_stops(schedule(routes), found), found)

    def test_nothing_near(self):
        self.assertEqual(planner._end_stops(schedule({}), []), [])

    def test_the_wider_radius_and_cap(self):
        self.assertEqual((planner.END_STOPS_METRES, planner.END_STOPS), (900, 36))


class EndStopsTripTests(SimpleTestCase):
    """Two of the 110 seeded journeys in docs/cl73-bus-stops/compare.py, on the bundled 2017 subway timetable and the
    bundled bus schedule (like test_bus_feeder_choice)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, **kw):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(live=False, table=self.table, **kw)["options"]

    def soonest(self, old_rule=False, **kw):
        """The soonest option's arrival, with CL-73's stops or the old rule (the nearest 12 within 650 m). The
        tests compare the two instead of pinning clock times, which move with each MTA bus file (#335)."""
        if not old_rule:
            options = self.plan(**kw)
        else:
            with patch.object(planner, "END_STOPS_METRES", 650), \
                    patch.object(planner, "_end_stops", lambda schedule, found: found[:12]):
                options = self.plan(**kw)
        self.assertTrue(options)
        return min(options, key=lambda o: o["arrive_at"]), options

    def test_staten_island_place_gets_the_express_bus_a_few_blocks_on(self):
        # Before: F -> R -> S93 or F -> SIM3C, the soonest at 13:28. The SIM33C stop is past the nearest 12: 13:06.
        trip = dict(start=ST_57_F, goal_point=(40.61321742064759, -74.12791525655697),
                    depart=datetime(2017, 7, 12, 12, 0, tzinfo=NY))
        best, options = self.soonest(**trip)
        before, _ = self.soonest(old_rule=True, **trip)
        self.assertLess(best["arrive_at"], before["arrive_at"], [o["routes"] for o in options])

    def test_canarsie_place_gets_a_bus_instead_of_a_long_walk(self):
        # Before: a 22.6 min walk to the L (09:40) or the BM2 (10:00). Now a B103 or B42 to the L as well, from 09:34.
        trip = dict(location=(40.63279677711932, -73.89923359488783), goal=ST_190,
                    depart=datetime(2017, 7, 12, 8, 0, tzinfo=NY))
        best, options = self.soonest(**trip)
        before, _ = self.soonest(old_rule=True, **trip)
        self.assertLess(best["arrive_at"], before["arrive_at"], [o["routes"] for o in options])
        self.assertTrue(any(leg.get("mode") == "bus" for leg in best["legs"]), best["routes"])


class OneFareBackupLineTests(SimpleTestCase):
    """Codex on #289 (8196610538): with stops 900 m out, a Q110 stop is near Bellerose, and the one slot for "a
    different line from the start" (from High St, a short walk from Clark St) went to A -> Z -> Q110 one stop -> E
    two stops -> Q43 for $6 at 18:26, over A -> Z -> Q43 for $3 at 18:31. The $3 trip vanished. The slot now keeps
    you inside the fare gates first, like the "another train after the bus" slot (CL-46)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def options(self):
        from myapp.test_nav import BELLEROSE_ADDRESS, CLARK_ST
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(start=CLARK_ST, goal_point=BELLEROSE_ADDRESS, goal_name="84-42 250 Street",
                                      depart=datetime(2017, 7, 12, 17, 0, tzinfo=NY), live=False)["options"]

    def test_the_one_fare_a_z_q43_trip_is_still_offered(self):
        options = self.options()
        one_fare = [o for o in options if o["fare"]["total"] <= 3]
        self.assertTrue(one_fare, [(o["routes"], o["fare"]["total"]) for o in options])
        soonest = min(o["arrive_at"] for o in one_fare)
        self.assertLess(soonest, int(datetime(2017, 7, 12, 18, 32, tzinfo=NY).timestamp()),
                             [(o["routes"], o["fare"]["total"]) for o in options])

    def test_the_backup_line_slot_prefers_one_fare(self):
        rides = lambda o: [leg["route"] for leg in o["legs"] if leg["kind"] == "ride"]
        for option in self.options():
            if option["fare"]["total"] > 3:
                self.assertNotIn("Q110", rides(option))  # the 5-ride, 2-fare backup isn't chosen over a $3 one
