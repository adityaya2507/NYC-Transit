"""CL-87 (BUG-111): the cheapest fare survives the cut. Found by Account 3's QA and Account 2's paired replay of #289 on
#3 (8223308358): with the wider bus-stop search, a trip paying twice at its second bus-subway transfer filled the slot
meant for a one-fare trip, and every cheaper trip was dropped."""
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, planner, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK


class Trip(dict):
    """A stand-in journey: planner code reads j["rides"]; these tests read attributes."""
    __getattr__ = dict.__getitem__


def trip(name, arrive, rides=3, leave=0, walk=0, rail=False):
    return Trip(name=name, arrive=arrive, rides=rides, leave=leave, walk=walk, rail=rail)


class CheapestMissingTests(SimpleTestCase):
    """planner._cheapest_missing on stand-in trips: cost = arrival, and the fares given."""

    def pick(self, kept, others, fares, limit=10_000):
        sensible = kept + others
        with patch.object(planner, "_leave", lambda j: j.leave):
            chosen = planner._cheapest_missing(
                kept, sensible, cost=lambda j: j.arrive, rail=lambda j: j.rail, walking=lambda j: j.walk,
                time_limit=limit, fare_of=lambda j: fares[j.name])
        return chosen.name if chosen else None

    def test_the_one_fare_trip_comes_back(self):
        # Case 816's shape: $10.25 express and a $6 trip kept, the $3 trip 9 min after the $6 one
        kept = [trip("express", 100), trip("two fares", 108, rides=5)]
        self.assertEqual(self.pick(kept, [trip("one fare", 117)], {"express": 10.25, "two fares": 6, "one fare": 3}),
                         "one fare")

    def test_nothing_added_when_a_kept_trip_is_as_cheap(self):
        kept = [trip("a", 100), trip("b", 110)]
        self.assertIsNone(self.pick(kept, [trip("c", 120)], {"a": 6, "b": 3, "c": 3}))

    def test_nothing_added_beyond_the_time_limit(self):
        kept = [trip("a", 100)]
        self.assertIsNone(self.pick(kept, [trip("slow", 200)], {"a": 6, "slow": 3}, limit=150))

    def test_the_cheapest_fare_first_then_the_quickest(self):
        kept = [trip("a", 100)]
        others = [trip("six", 105), trip("three late", 130), trip("three soon", 120)]
        self.assertEqual(self.pick(kept, others, {"a": 9, "six": 6, "three late": 3, "three soon": 3}), "three soon")

    def test_railroad_and_unpriced_trips_take_no_part(self):
        kept = [trip("lirr", 90, rail=True), trip("a", 100)]
        others = [trip("other lirr", 95, rail=True), trip("unpriced", 101)]
        fares = {"lirr": 0, "a": 6, "other lirr": 1, "unpriced": None}
        self.assertIsNone(self.pick(kept, others, fares))

    def test_fares_are_not_worked_out_when_a_kept_trip_pays_once(self):
        asked = []
        kept = [trip("a", 100)]
        with patch.object(planner, "_leave", lambda j: j.leave):
            planner._cheapest_missing(kept, kept + [trip("b", 101)], cost=lambda j: j.arrive, rail=lambda j: False,
                                      walking=lambda j: 0, time_limit=500,
                                      fare_of=lambda j: asked.append(j.name) or 3.0)
        self.assertEqual(asked, ["a"])


class _OnTheTestTimetable(SimpleTestCase):
    """Plans on the 2017 test timetable and the bundled bus schedule, offline, no elevator outages."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        buses.current(wait_seconds=120)

    def options(self, **kw):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch("myapp.planner._blocked_stations", return_value=(set(), True)):
            return planner.plan_timed(live=False, max_walk_m=kw.pop("max_walk_m", None), **kw)["options"]

    def summary(self, options):
        return [(o["routes"], o["fare"]["total"], o["minutes"]) for o in options]


class MatrixCaseTests(_OnTheTestTimetable):
    """Matrix cases 816 and 804 ("short_walk", journey_checks.cases), on the 2017 test timetable and the bundled bus
    schedule. Before CL-87, 816 offered $6 and $10.25 only, and 804's cheapest was $7.25."""

    def options(self, **kw):
        return super().options(max_walk_m=400, **kw)  # "short_walk" cases

    def test_816_bushwick_to_staten_island_keeps_a_3_dollar_trip(self):
        options = self.options(location=(40.70261, -73.93867), goal_point=(40.60476, -74.08136),
                               depart=datetime(2017, 7, 12, 8, 53, tzinfo=NY))
        cheapest = min(options, key=lambda o: o["fare"]["total"])
        self.assertEqual(cheapest["fare"]["total"], 3.0, self.summary(options))
        self.assertIn("cheapest", cheapest["labels"])

    def test_804_washington_heights_to_staten_island_keeps_a_6_dollar_trip(self):
        options = self.options(location=(40.84112, -73.93759), goal_point=(40.58295, -74.09877),
                               depart=datetime(2017, 7, 12, 18, 13, tzinfo=NY))
        self.assertLessEqual(min(o["fare"]["total"] for o in options), 6.0, self.summary(options))


class QaJourneyTests(_OnTheTestTimetable):
    """Account 3's journeys 657 and 557 (#3, 8222774634; Codex 8223467967). The cheaper trip was lost in the search, not
    in _choose: the search keeps one way to each station, and an express bus led, so the usual alternative searches
    skipped its lines rather than the regular-fare trip's. Hence _regular_alternatives."""

    def test_657_washington_heights_to_parkchester_keeps_the_3_dollar_trip_at_the_same_arrival(self):
        options = self.options(location=(40.83757, -73.94226), goal_point=(40.82854, -73.84802),
                               depart=datetime(2017, 7, 12, 17, 24, tzinfo=NY))
        by = int(datetime(2017, 7, 12, 18, 25, 6, tzinfo=NY).timestamp())
        self.assertTrue(any(o["fare"]["total"] <= 3.0 and o["arrive_at"] <= by for o in options), self.summary(options))

    def test_557_jamaica_to_inwood_keeps_a_6_dollar_trip_beside_the_express_bus(self):
        options = self.options(location=(40.6979, -73.83143), goal_point=(40.8673, -73.91548),
                               depart=datetime(2017, 7, 15, 19, 52, tzinfo=NY))
        by = int(datetime(2017, 7, 15, 21, 16, 30, tzinfo=NY).timestamp())
        self.assertTrue(any(o["fare"]["total"] <= 6.0 and o["arrive_at"] <= by for o in options), self.summary(options))


SLOW_SECONDS_PER_SEARCH = 1.1  # Codex's simulated slow server (#309, 8224923521): each search "takes" this long


class _SlowServer:
    """Each router.raptor call advances the planner's clock by SLOW_SECONDS_PER_SEARCH, so the optional searches stop
    at EXTRA_SEARCH_BUDGET_SECONDS. Appended last, the regular-fare alternatives never ran on a slow server, and 657
    and 557 lost their cheaper trips again."""

    def options(self, **kw):
        calls = [0]
        real_raptor = planner.router.raptor

        def counted(*args, **kwargs):
            calls[0] += 1
            return real_raptor(*args, **kwargs)

        clock = SimpleNamespace(monotonic=lambda: SLOW_SECONDS_PER_SEARCH * calls[0], time=time.time)
        with patch.object(planner.router, "raptor", counted), patch.object(planner, "time", clock):
            return super().options(**kw)


class SlowServerMatrixCaseTests(_SlowServer, MatrixCaseTests):
    """Cases 816 and 804 on a slow server."""


class SlowServerQaJourneyTests(_SlowServer, QaJourneyTests):
    """Account 3's 657 and 557 on a slow server."""

    def test_657_still_offers_the_quicker_express_bus(self):
        # Codex (8224923521): run before the first-line search, the alternatives cost 657 its $7.25 B > 4 > BxM8
        options = self.options(location=(40.83757, -73.94226), goal_point=(40.82854, -73.84802),
                               depart=datetime(2017, 7, 12, 17, 24, tzinfo=NY))
        by = int(datetime(2017, 7, 12, 18, 21, 42, tzinfo=NY).timestamp())
        self.assertTrue(any(o["arrive_at"] <= by for o in options), self.summary(options))


class NextBoatTests(_OnTheTestTimetable):
    """Account 2 on #309 (8225929164): LaGuardia -> Staten Island. Since #292 the $6 bus > 7 > 5 trips walk from
    Bowling Green to an earlier boat, and the $3 trip on the next boat, 30 min later, was past the one-fare limit, so
    no $3 trip was offered. CHEAPER_FARE_SLACK_SECONDS allows one boat later."""

    def test_1372_and_1374_keep_a_3_dollar_trip(self):
        for location, goal, at in (((40.77513, -73.87006), "509", datetime(2017, 7, 12, 12, 14, tzinfo=NY)),
                                   ((40.77516, -73.86938), "523", datetime(2017, 7, 12, 7, 17, tzinfo=NY))):
            with self.subTest(goal):
                options = self.options(location=location, goal=goal, depart=at)
                self.assertEqual(min(o["fare"]["total"] for o in options), 3.0, self.summary(options))


class NoLoopTests(_OnTheTestTimetable):
    """Codex on #309 (2b08f4a): with the 45 min allowance, matrix case 369 (step-free, 389 -> 366, Wed 17:12) was
    offered a $3 4 -> 6 via Grand Central, riding through stations twice. The cheapest-fare search skips loops."""

    def test_369_gets_no_loop(self):
        from myapp import journey_checks
        case = journey_checks.cases(self.table)[369]
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch("myapp.planner._blocked_stations", return_value=(set(case.blocked), True)):
            answer = planner.plan_timed(live=False, **case.ask)
        self.assertFalse(journey_checks.problems_with(case, answer), self.summary(answer["options"]))

    def test_a_loop_is_recognised(self):
        stops = ["a", "b", "c", "b", "d"]
        line = SimpleNamespace(stops=stops)
        self.assertTrue(planner._rides_through_twice({"parts": [("ride", line, 0, 0, 4)]}))
        self.assertFalse(planner._rides_through_twice({"parts": [("ride", line, 0, 0, 2), ("ride", line, 0, 2, 3)]}))
