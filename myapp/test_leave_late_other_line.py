"""CL-86 (Codex on #300): a trip leaves on the latest train that still makes its connection, of any subway line
between the same two stations, not only the line the search happened to find first.

At 05:10 from Intervale Av to Woodlawn, the 5 at 05:20 and the 2 at 05:23:30 both reach 149 St-Grand Concourse in
time for the same 4, arriving 06:00. Once CL-85 changed the 5's trip at 149 St, the 2's twin was folded into it and the
rider was told to leave 3.5 minutes earlier than needed. `router._leave_late` now takes the later 2, with the same
change time and LEAVE_LATE_SPARE_SECONDS margin as for a later train of the same line."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, router, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
CHANGE = 180  # seconds to change trains at L in these tests
RIDE = 300  # I to L on either line
FIRST_START = 0  # the 5 leaves I
FOUR_AT_L = 1200  # the 4 leaves L


class OtherLineTests(SimpleTestCase):
    """The 5 and the 2 from I to L; the 4 from L to W."""

    def plan(self, two_start=400, allowed=None, mode="subway", two_live=False, four_at=FOUR_AT_L):
        five = router.Route("5", "S", ["I", "L"], [0, RIDE], [FIRST_START], mode=mode)
        two = router.Route("2", "S", ["I", "L"], [0, RIDE], [two_start], mode=mode, live=two_live)
        four = router.Route("4", "N", ["L", "W"], [0, 1200], [four_at], mode=mode)
        routes = [five, two, four]
        options = router.Options(allowed=allowed, change=lambda sid, same: CHANGE)
        journey = router.raptor(routes, router.index_routes(routes), {}, [("I", 0)], {"W": 0}, 0, options)[-1]
        return [(p[1].route, p[1].starts[p[2]]) for p in journey["parts"] if p[0] == "ride"], journey["arrive"]

    def test_the_later_train_of_another_line_is_taken(self):
        rides, arrive = self.plan()
        self.assertEqual(rides, [("2", 400), ("4", FOUR_AT_L)])
        self.assertEqual(arrive, FOUR_AT_L + 1200)  # the same 4, so the same arrival

    def test_the_margin_is_the_same_as_for_the_same_line(self):
        latest = FOUR_AT_L - CHANGE - router.LEAVE_LATE_SPARE_SECONDS - RIDE  # just in time, with the spare
        self.assertEqual(self.plan(two_start=latest)[0][0], ("2", latest))
        self.assertEqual(self.plan(two_start=latest + 1)[0][0], ("5", FIRST_START))

    def test_not_a_line_the_search_may_not_take(self):
        rides, _ = self.plan(allowed=lambda route: route != "2")
        self.assertEqual(rides[0], ("5", FIRST_START))

    def test_not_for_buses(self):
        """Another bus route between the same stops can be an express fare."""
        self.assertEqual(self.plan(mode="bus")[0][0], ("5", FIRST_START))

    def test_not_a_timetable_train_for_a_live_one_or_the_other_way(self):
        self.assertEqual(self.plan(two_live=True)[0][0], ("5", FIRST_START))

    def test_without_a_route_filter_only_the_same_line(self):
        """`leave_by` calls `_leave_late` without one (arrive-by keeps its own last-train rule)."""
        five = router.Route("5", "S", ["I", "L"], [0, RIDE], [FIRST_START])
        two = router.Route("2", "S", ["I", "L"], [0, RIDE], [400])
        four = router.Route("4", "N", ["L", "W"], [0, 1200], [FOUR_AT_L])
        routes = [five, two, four]
        journey = {"arrive": FOUR_AT_L + 1200, "rides": 2, "final_walk": 0,
                   "parts": [("start", "I", 0, 0), ("ride", five, 0, 0, 1), ("ride", four, 0, 0, 1)]}
        moved = router._leave_late(journey, lambda sid, same: CHANGE, routes, router.index_routes(routes))
        self.assertIs(moved["parts"][1][1], five)


class IncomingChangeTests(SimpleTestCase):
    """Codex on #308: a middle train swapped for another line's must still be reachable from the train before it.
    A runs south from I to 101; B (south) and C (north) both run 101 -> Y; D runs Y -> W. At 101, by the MTA's own
    change times, staying southbound is a cross-platform change and turning north is the full change."""

    def plan(self, c_start):
        a = router.Route("A", "S", ["I", "101"], [0, RIDE], [0])
        b = router.Route("B", "S", ["101", "Y"], [0, RIDE], [360])
        c = router.Route("C", "N", ["101", "Y"], [0, RIDE], [c_start])
        d = router.Route("D", "N", ["Y", "W"], [0, RIDE], [1200])
        routes = [a, b, c, d]
        options = router.Options(allowed=lambda route: True, change=tr.change_seconds)
        journey = router.raptor(routes, router.index_routes(routes), {}, [("I", 0)], {"W": 0}, 0, options)[-1]
        return [(p[1].route, p[1].starts[p[2]]) for p in journey["parts"] if p[0] == "ride"]

    def test_not_onto_a_train_the_change_misses(self):
        self.assertEqual(tr.change_seconds("101", True), 60)  # what the fixture relies on
        self.assertEqual(tr.change_seconds("101", False), 180)
        self.assertEqual(self.plan(c_start=380), [("A", 0), ("B", 360), ("D", 1200)])  # 80 s isn't 180

    def test_onto_it_when_the_full_change_fits(self):
        self.assertEqual(self.plan(c_start=RIDE + 180), [("A", 0), ("C", RIDE + 180), ("D", 1200)])

    def test_one_second_short_is_not_enough(self):
        self.assertEqual(self.plan(c_start=RIDE + 179)[1], ("B", 360))


class IntervaleAvTests(SimpleTestCase):
    """The case Codex found on #300, on the bundled 2017 timetable (12 Jul 2017 is a Wednesday)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, **when):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(start="431", goal="378", live=False, table=self.table, avoid=("bus",),
                                      **when)["options"]

    def test_depart_at_leaves_on_the_later_2(self):
        options = self.plan(depart=datetime(2017, 7, 12, 5, 10, tzinfo=NY))
        best = min(options, key=lambda o: o["arrive_at"])
        self.assertEqual(best["arrive_at"], datetime(2017, 7, 12, 6, 0, tzinfo=NY).timestamp())
        self.assertEqual(best["leave_at"], datetime(2017, 7, 12, 5, 23, 30, tzinfo=NY).timestamp())
        self.assertEqual(best["routes"], ["2", "4"])
        self.assertEqual(best["fare"]["total"], 3)
        first = next(leg for leg in best["legs"] if leg["kind"] == "ride")
        self.assertEqual(first["to"]["id"], "435")  # still the change at 149 St (CL-85), not on to 138 St

    def test_arrive_by_is_unchanged(self):
        options = self.plan(arrive_by=datetime(2017, 7, 12, 6, 0, tzinfo=NY))
        self.assertIn(datetime(2017, 7, 12, 5, 23, 30, tzinfo=NY).timestamp(), [o["leave_at"] for o in options])
