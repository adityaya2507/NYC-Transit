"""CL-94 / BUG-112: a walk via a bus stop no longer passes for one fare twice.

With #289's route-aware stops, Amsterdam Av/W 161 St -> Yellowstone Blvd/65 Av (Sat 17:45) lost C > E > R for $3
(72.0 min). `router.raptor` adds STREET_WALK_TOLL_SECONDS to a street walk between rides, but not to a walk to or from
a bus stop: one fare covers a change to or from a bus. A one-fare search (no street walks) took C > M5 > R, which
changes to and from a bus twice and pays $6, and its arrival took the R's stations from C > E > R. A one-fare search
now leaves a second walk via a bus stop out. The other half of BUG-112 (A > F > Q23, 65.8 min, lost because the
untolled M5 walk takes 57 St (F) from the A's tolled street walk) is CL-95: see test_paid_labels.

Without the one-fare search's version, BUG-105's $6 D > E > Q45 > Q17 came only as a $9 trip that walks along the
street from 7 Av back to 50 St to board the same E it could have changed to at 7 Av. The journey rebuild now changes
at the station the first train is left at (`_no_backtracking`), so it's the $6 trip again."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, planner, router, timetable

TEN = 10 * 3600
MIN = 60
BUS = router.BUS_WALK


def rides(journey):
    return [p[1].route for p in journey["parts"] if p[0] == "ride"]


def twice_network():
    """From "a" the C reaches "x" at 10:05 and "z" at 10:10. A bus walk from "x" to the M (10:06, at "b2" 10:12), a bus
    walk on to "y" (10:13) and the R (10:14, at "g" 10:24): C > M > R changes to and from a bus twice. Or the E from
    "z" (10:12, at "g" 10:27): one fare."""
    routes = [
        router.Route("C", "S", ["a", "x", "z"], [0, 5 * MIN, 10 * MIN], [TEN]),
        router.Route("M", "S", ["b1", "b2"], [0, 6 * MIN], [TEN + 6 * MIN], mode="bus"),
        router.Route("R", "S", ["y", "g"], [0, 10 * MIN], [TEN + 14 * MIN]),
        router.Route("E", "S", ["z", "g"], [0, 15 * MIN], [TEN + 12 * MIN]),
    ]
    walks = {"x": [("b1", 1, BUS)], "b2": [("y", 1, BUS)]}
    return routes, router.index_routes(routes), walks


def twice_search(goal="g", street_walks=True):
    routes, serving, walks = twice_network()
    return router.raptor(routes, serving, walks, [("a", 0)], {goal: 0}, TEN, router.Options(street_walks=street_walks))


class SecondBusTransferTests(SimpleTestCase):
    def test_a_one_fare_search_doesnt_change_to_and_from_a_bus(self):
        found = twice_search(street_walks=False)
        self.assertEqual(rides(found[-1]), ["C", "E"])
        self.assertFalse(any(rides(j) == ["C", "M", "R"] for j in found))

    def test_a_one_fare_search_still_changes_to_a_bus_once(self):
        found = twice_search(goal="b2", street_walks=False)
        self.assertEqual(rides(found[-1]), ["C", "M"])

    def test_the_trip_that_pays_again_is_still_offered_when_quicker(self):
        # Tolled like a street walk, not forbidden: nothing else reaches "y", so C > M > R is still the quickest
        found = twice_search()
        self.assertEqual(rides(found[-1]), ["C", "M", "R"])
        self.assertEqual(found[-1]["arrive"], TEN + 24 * MIN)

    def test_counting_changes_to_and_from_a_bus(self):
        routes, _, _ = twice_network()
        c = (TEN + 5 * MIN, ("ride", 0, 0, 0, 1))  # the C from "a" (a start) to "x"
        to_bus = (TEN + 6 * MIN, ("walk", "x", BUS, c))
        m = (TEN + 12 * MIN, ("ride", 1, 0, 0, 1))  # the M from "b1"
        labels = [{"a": (TEN, ("start", 0))}, {"x": c, "b1": to_bus}, {"b2": m}]
        self.assertEqual(router._bus_changes(c, labels, 1, routes), 0)
        self.assertEqual(router._bus_changes(m, labels, 2, routes), 1)  # C, a bus walk, M: one change
        labels[1]["b1"] = (TEN, ("start", 0))  # the M boarded at the start
        self.assertEqual(router._bus_changes(m, labels, 2, routes), 0)

    def test_a_free_boat_between_two_buses_is_one_change(self):
        # S51 > SIF > M15 (matrix case 535): one fare, so a one-fare search may still walk on to the M15
        routes = [
            router.Route("S51", "N", ["s", "b1"], [0, 10 * MIN], [TEN], mode="bus"),
            router.Route("SIF", "N", ["sg", "wh"], [0, 25 * MIN], [TEN + 15 * MIN], free=True),
            router.Route("M15", "N", ["b2", "g"], [0, 20 * MIN], [TEN + 45 * MIN], mode="bus"),
        ]
        walks = {"b1": [("sg", 2, BUS)], "wh": [("b2", 3, BUS)]}
        found = router.raptor(routes, router.index_routes(routes), walks, [("s", 0)], {"g": 0}, TEN,
                              router.Options(street_walks=False))
        self.assertEqual(rides(found[-1]), ["S51", "SIF", "M15"])


class WalkBackToTheSameTrainTests(SimpleTestCase):
    """4 Av-9 St -> Bellerose (BUG-105's example): the D to 7 Av, a street walk to 50 St and the E back through 7 Av
    paid a second fare for the train it could have changed to at 7 Av. The one-fare search used to find the in-station
    change only because it took D > E > Q45 > Q17's second bus change for one fare; now the rebuild finds it."""

    def search(self):
        routes = [
            router.Route("D", "S", ["a", "s7"], [0, 5 * MIN], [TEN]),  # at 7 Av 10:05
            router.Route("E", "S", ["s50", "s7", "g"], [0, 2 * MIN, 22 * MIN], [TEN + 8 * MIN]),  # 7 Av 10:10
        ]
        walks = {"s7": [("s50", 2, False)]}
        return router.raptor(routes, router.index_routes(routes), walks, [("a", 0)], {"g": 0}, TEN)

    def test_changes_at_the_station_instead_of_walking_back(self):
        journey = self.search()[-1]
        self.assertEqual([p[0] for p in journey["parts"]], ["start", "ride", "ride"])
        e = journey["parts"][-1]
        self.assertEqual(e[1].stops[e[3]], "s7")
        self.assertEqual(journey["arrive"], TEN + 30 * MIN)

    def test_keeps_the_walk_when_the_change_is_too_short(self):
        slow = lambda station, same_direction: 6 * MIN  # ready at 10:11, after the E leaves 7 Av
        routes = [
            router.Route("D", "S", ["a", "s7"], [0, 5 * MIN], [TEN]),
            router.Route("E", "S", ["s50", "s7", "g"], [0, 2 * MIN, 22 * MIN], [TEN + 8 * MIN]),
        ]
        walks = {"s7": [("s50", 2, False)]}
        journey = router.raptor(routes, router.index_routes(routes), walks, [("a", 0)], {"g": 0}, TEN,
                                router.Options(change=slow))[-1]
        self.assertIn("walk", [p[0] for p in journey["parts"]])


FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
# The bus patterns this journey can use, cut from the bundled schedule of 23 Dec 2026 (testdata/build_bus_bug112.py),
# so the test keeps running after the bundled buses move past 19 Dec 2026 (Codex on #320).
BUS_FIXTURE = Path(__file__).with_name("testdata") / "bus_bug112.json.gz"
SHIFTED_START, SHIFTED_END = "20260101", "20271231"  # CL-93: the 2017 subway services moved to run beside the buses
AMSTERDAM_W161, YELLOWSTONE_65 = "404853", "552935"  # bus stops: CL-93's BUG-112 journey
SAT_1745 = datetime(2026, 12, 19, 17, 45, tzinfo=timetable.NEW_YORK)
WED_1300 = datetime(2026, 12, 16, 13, 0, tzinfo=timetable.NEW_YORK)
WED_2340 = datetime(2026, 12, 16, 23, 40, tzinfo=timetable.NEW_YORK)
# CL-93's three fare controls (Codex on #320): each has a $3 option that a paid label must not take away. The
# options are CL-93's for the queue base `c749326` (docs/cl93-multimodal/multimodal-queue.csv), unchanged by
# CL-94 and CL-95: (minutes, fare, lines) in the planner's order.
FARE_CONTROLS = {
    ("403513", "503406", WED_2340): [(60.6, 3.0, "M66 > F"), (72.1, 3.0, "D > F"), (72.1, 6.0, "1 > F")],
    ("303417", "103985", WED_1300): [(66.3, 3.0, "G > L > 4 > Bx6-SBS"), (73.0, 3.0, "G > L > 5"),
                                     (81.0, 3.0, "B44-SBS > 5"), (69.1, 3.0, "G > L > 5 > Bx21")],
    ("103936", "350074", SAT_1745): [(115.0, 3.0, "2 > Q > B36"), (115.0, 3.0, "6 > Q > B36"),
                                     (124.0, 3.0, "2 > B44-SBS")],
}


class Bug112JourneyTests(SimpleTestCase):
    """The journey itself (CL-93's set-up: 2017 subway timetable moved to December 2026, the buses of 23 Dec 2026's
    bundle, offline)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        raw = timetable._read(FIXTURE)
        for s in raw["services"].values():
            s["start"], s["end"], s["add"], s["remove"] = SHIFTED_START, SHIFTED_END, [], []
        cls.table = timetable.Timetable(raw)
        cls.schedule = buses.load(BUS_FIXTURE)

    def test_the_bus_slice_covers_the_day(self):
        # Never a skip: if this fails, rebuild the slice from a bundle that covers 19 Dec 2026
        stamp = SAT_1745.strftime("%Y%m%d")
        self.assertTrue(self.schedule.first <= stamp <= self.schedule.last)
        for when in (SAT_1745, WED_1300):
            self.assertEqual(self.schedule.reference_day(when.date()), (when.date(), True))

    def plan(self, start_stop, goal_stop, when):
        start, goal = self.schedule.stops[start_stop][1:3], self.schedule.stops[goal_stop][1:3]
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(buses, "current", return_value=self.schedule):
            answer = planner.plan_timed(location=start, goal_point=goal, depart=when, live=False, table=self.table)
        minutes = lambda o: round((o["arrive_at"] - when.timestamp()) / 60, 1)
        line = lambda o: " > ".join(leg["route"] for leg in o["legs"] if leg.get("route") and leg.get("mode") != "walk")
        return [(minutes(o), o["fare"]["total"], line(o)) for o in answer["options"]]

    def options(self):
        return [(m, fare) for m, fare, _ in self.plan(AMSTERDAM_W161, YELLOWSTONE_65, SAT_1745)]

    def test_the_quickest_one_fare_trip_is_back(self):
        # C > E > R, $3 in 72.0 min (with #289 and without CL-94: only C > E, $3 in 76.8)
        self.assertEqual(min(m for m, fare in self.options() if fare == 3.0), 72.0)

    def test_the_quickest_trip_is_back(self):
        # A > F > Q23, $6 in 65.8 min: the A's street walk to 57 St, which the M5's untolled bus walk beat to the
        # station, is kept as paid again (BUG-112 part 1, CL-95)
        self.assertEqual(min(m for m, _ in self.options()), 65.8)

    def test_the_whole_answer(self):
        self.assertEqual(self.plan(AMSTERDAM_W161, YELLOWSTONE_65, SAT_1745),
                         [(72.0, 3.0, "C > E > R"), (65.8, 6.0, "A > F > Q23"), (70.0, 6.0, "A > R"),
                          (70.0, 6.0, "C > M5 > R")])

    def test_the_fare_controls_keep_their_options(self):
        for (start, goal, when), expected in FARE_CONTROLS.items():
            with self.subTest(start=start, goal=goal):
                self.assertEqual(self.plan(start, goal, when), expected)
