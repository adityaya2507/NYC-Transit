"""CL-77 / BUG-100: an option that only costs more isn't offered beside a cheaper one; one that saves walking stays.

Codex's acceptance criteria on #283 (8186490213): case 280 shows the $3 trip only; cases 1579 and 1652 keep the $6
twin that halves the walk, after the $3 one.
"""
from datetime import datetime
from unittest.mock import patch

from django.test import SimpleTestCase

from . import buses, journey_checks, planner, timetable
from . import transit as tr

DOMINATED_CASE = 280  # Avenue N -> Astoria-Ditmars, arrive by: F > N changing at Herald Sq ($3) or out to Prince St ($6)
TRADE_OFF_CASES = (1579, 1652)  # the $6 twin walks 282 / 288 m instead of 576 m
BEDFORD_PARK, EIGHTH_ST_NYU = "211", "16"
DEKALB_AV, JACKSON_AV = "26", "433"


def option(fare, leave, arrive, walk_m, transfers=1, first="F", also=(), **fare_extra):
    legs = [{"kind": "walk"}, {"kind": "ride", "route": first, "also": list(also)}]
    return {"fare": {"total": fare, **fare_extra}, "leave_at": leave, "arrive_at": arrive, "walk_m": walk_m,
            "transfers": transfers, "labels": [], "legs": legs}


class DropDearerTwinsTests(SimpleTestCase):
    def test_a_twin_that_pays_more_and_walks_no_less_goes(self):
        cheap, dear = option(3.0, 0, 3600, 0), option(6.0, 0, 3600, 166)
        self.assertEqual(planner._drop_dearer_twins([cheap, dear]), [cheap])
        self.assertEqual(planner._drop_dearer_twins([dear, cheap]), [cheap])

    def test_a_twin_that_pays_more_to_walk_less_stays(self):
        cheap, dear = option(3.0, 0, 3600, 576), option(6.0, 0, 3600, 282)
        self.assertEqual(planner._drop_dearer_twins([cheap, dear]), [cheap, dear])

    def test_a_shorter_walk_another_option_already_gives_is_no_reason(self):
        cheap, dear, covering = option(3.0, 0, 3600, 576), option(6.0, 0, 3600, 282), option(3.0, 60, 3500, 200, 2)
        self.assertEqual(planner._drop_dearer_twins([cheap, dear, covering]), [cheap, covering])

    def test_a_dearer_trip_that_is_quicker_or_simpler_stays(self):
        cheap = option(3.0, 0, 3600, 300)
        for other in (option(6.0, 0, 3300, 300),  # arrives earlier
                      option(6.0, 120, 3600, 300),  # leaves later
                      option(6.0, 0, 3600, 300, transfers=0)):  # one change fewer
            self.assertEqual(planner._drop_dearer_twins([cheap, other]), [cheap, other])

    def test_a_dearer_trip_that_is_slower_and_walks_more_goes(self):
        quick, slow = option(3.0, 0, 3600, 0), option(6.0, -180, 4320, 448)
        self.assertEqual(planner._drop_dearer_twins([quick, slow]), [quick])

    def test_a_dearer_trip_boarding_another_line_stays_as_the_backup(self):
        quick, other_line = option(3.0, 0, 3600, 0, first="Q"), option(6.0, -180, 4320, 448, first="R")  # DeKalb Av
        self.assertEqual(planner._drop_dearer_twins([quick, other_line]), [quick, other_line])

    def test_lines_making_the_same_ride_count_as_the_same_first_train(self):
        on_the_2, on_the_3 = option(3.0, 0, 3600, 0, first="2", also=["3"]), option(6.0, 0, 3600, 200, first="3")
        self.assertEqual(planner._drop_dearer_twins([on_the_2, on_the_3]), [on_the_2])

    def test_unpriced_fares_are_never_compared(self):
        cheap = option(3.0, 0, 3600, 0)
        lirr = option(6.0, 0, 3600, 100, lirr_unpriced=True)
        self.assertEqual(planner._drop_dearer_twins([cheap, lirr]), [cheap, lirr])
        self.assertEqual(planner._drop_dearer_twins([option(None, 0, 3600, 0), cheap]), [option(None, 0, 3600, 0), cheap])

    def test_two_twins_cannot_remove_each_others_reason_to_stay(self):
        cheap = option(3.0, 0, 3600, 576)
        a, b = option(6.0, 0, 3600, 282), option(6.0, 0, 3600, 282)
        kept = planner._drop_dearer_twins([cheap, a, b])
        self.assertEqual(len(kept), 2)
        self.assertIs(kept[0], cheap)
        self.assertEqual(kept[1]["walk_m"], 282)

    def test_the_order_of_the_answer_is_kept(self):
        a, b, c = option(3.0, 0, 3600, 100), option(6.0, 0, 3600, 200), option(3.0, 0, 3000, 900, 2)
        self.assertEqual(planner._drop_dearer_twins([c, b, a]), [c, a])


class MatrixTwinTests(SimpleTestCase):
    """The journey-matrix cases Codex replayed (offline, 2017 test timetable)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = journey_checks.load_timetable()
        buses.current(wait_seconds=60)
        cls.cases = journey_checks.cases(cls.table)

    def answer(self, index):
        case = self.cases[index]
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "_blocked_stations", return_value=(set(case.blocked), True)):
            return planner.plan_timed(live=False, **case.ask)["options"]

    def station_answer(self, a, b, when):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(start=a, goal=b, start_name=tr.station_name(a), goal_name=tr.station_name(b),
                                      depart=when, live=False)["options"]

    def test_case_280_shows_the_one_fare_trip_only(self):
        options = self.answer(DOMINATED_CASE)
        self.assertEqual([(o["fare"]["total"], o["routes"]) for o in options], [(3.0, ["F", "N"])])

    def test_cases_1579_and_1652_keep_the_shorter_walk_for_a_second_fare(self):
        for index in TRADE_OFF_CASES:
            options = self.answer(index)
            fares = [o["fare"]["total"] for o in options if o["fare"]["total"] in (3.0, 6.0)]
            self.assertEqual(fares[:2], [3.0, 6.0], index)
            cheap, dear = (next(o for o in options if o["fare"]["total"] == f) for f in (3.0, 6.0))
            self.assertLess(dear["walk_m"], cheap["walk_m"], index)
            self.assertIn(tr.LEAST_WALKING, dear["labels"], index)

    def test_no_option_only_costs_more(self):
        for index in (DOMINATED_CASE, *TRADE_OFF_CASES):
            options = self.answer(index)
            self.assertEqual(planner._drop_dearer_twins(options), options, index)

    def test_bug_100_examples(self):
        late = self.station_answer(BEDFORD_PARK, EIGHTH_ST_NYU, datetime(2017, 7, 12, 23, 40, tzinfo=timetable.NEW_YORK))
        self.assertNotIn(["D", "N"], [o["routes"] for o in late])  # $6, a minute after D > Q for $3
        self.assertIn(["D", "Q"], [o["routes"] for o in late])
        saturday = self.station_answer(DEKALB_AV, JACKSON_AV, datetime(2017, 7, 15, 17, 45, tzinfo=timetable.NEW_YORK))
        self.assertEqual(saturday[0]["routes"], ["Q", "2"])  # one fare leads; R > walk > 2 stays as the R backup
