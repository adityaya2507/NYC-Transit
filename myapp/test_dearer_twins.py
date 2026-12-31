"""CL-77 / BUG-100: an option that only costs more isn't offered beside a cheaper one; one that saves walking stays.

Codex's acceptance criteria on #283 (8186490213): case 280 shows the $3 trip only; cases 1579 and 1652 keep the $6
twin that halves the walk, after the $3 one. 1652 changes with CL-75 (#292), so case 210 stands in for it.
"""
from datetime import datetime
from unittest.mock import patch

from django.test import SimpleTestCase

from . import buses, journey_checks, planner, timetable
from . import transit as tr

DOMINATED_CASE = 280  # Avenue N -> Astoria-Ditmars, arrive by: F > N changing at Herald Sq ($3) or out to Prince St ($6)
# The $6 twin walks 282 m instead of 576 m (3 > W > ferry), and 211 m instead of 378 m (E > Q). Codex's second case,
# 1652, gets a better $3 trip with CL-75 (#292: A > 2 to the ferry, 301 m), so 210 stands in for it: no ferry.
TRADE_OFF_CASES = (1579, 210)
# Codex on #286: the $6 one-change trip walks least of the one-change trips; walking less still needs more changes
# Codex on #286 (8223588310): pin 1652's improved one-fare trip, (fare, lines, metres walked, arrival)
IMPROVED_CASE = (1652, (3.0, ["A", "2", "SIF", "SI"], 301, "22:23"))
# 763's $6 E > 2 (288 m) rode the E past 42 St to 34 St-Penn and the 2 back: #300 (BUG-109) drops it. 1519 keeps the pattern.
NOT_COVERED_CASES = {1519: (["A", "R"], 160)}
# Case 763, Jamaica Center -> E 180 St: the E > 2 changes at 42 St-Port Authority -> Times Sq, not past it at 34 St-Penn
LINKED_CHANGE_CASE = (763, "163", "317", 320, "19:06")
PENN_STATION_E, PENN_STATION_2 = "164", "318"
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

    def test_one_option_must_be_as_good_in_every_way(self):
        """Codex on #286: a shorter walk from one option and a same-time trip from another don't add up."""
        cheap, dear = option(3.0, 0, 3600, 320), option(6.0, 0, 3600, 288)  # case 763
        more_changes = option(3.0, 0, 3000, 243, transfers=2)
        self.assertEqual(planner._drop_dearer_twins([more_changes, cheap, dear]), [more_changes, cheap, dear])
        leaves_earlier = option(3.0, -120, 3600, 160)  # the shorter walk needs setting off earlier
        self.assertEqual(planner._drop_dearer_twins([cheap, dear, leaves_earlier]), [cheap, dear, leaves_earlier])
        better_in_every_way = option(3.0, 0, 3600, 200)
        self.assertEqual(planner._drop_dearer_twins([cheap, dear, better_in_every_way]), [cheap, better_in_every_way])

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

    def test_two_equal_twins_never_drop_each_other(self):
        cheap = option(3.0, 0, 3600, 0)
        a, b = option(6.0, 0, 3600, 282), option(6.0, 0, 3600, 282)
        self.assertEqual(planner._drop_dearer_twins([a, b]), [a, b])
        self.assertEqual(planner._drop_dearer_twins([cheap, a, b]), [cheap])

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

    def test_a_shorter_walk_for_a_second_fare_stays(self):
        for index in TRADE_OFF_CASES:
            options = self.answer(index)
            # The $6 trip that walks less stays beside the $3 one. (Since CL-95, 210 also leads with a $6 E > G > Q,
            # 14 min sooner than the $3 E > Q: its street walk to the G was hidden by a slower one-fare arrival.)
            cheap = next(o for o in options if o["fare"]["total"] == 3.0)
            dear = next(o for o in options if o["fare"]["total"] == 6.0 and o["walk_m"] < cheap["walk_m"])
            self.assertLess(dear["walk_m"], cheap["walk_m"], index)
            self.assertIn(tr.LEAST_WALKING, dear["labels"], index)

    def test_a_shorter_walk_with_fewer_changes_stays(self):
        for index, (routes, walk_m) in NOT_COVERED_CASES.items():
            options = self.answer(index)
            self.assertIn((6.0, routes, walk_m), [(o["fare"]["total"], o["routes"], o["walk_m"]) for o in options], index)

    def test_case_1652_gets_the_shorter_one_fare_walk_to_the_ferry(self):
        index, (fare, routes, walk_m, arrive) = IMPROVED_CASE
        options = self.answer(index)
        shown = [(o["fare"]["total"], o["routes"], o["walk_m"],
                  datetime.fromtimestamp(o["arrive_at"], timetable.NEW_YORK).strftime("%H:%M")) for o in options]
        self.assertEqual(shown[0], (fare, routes, walk_m, arrive), shown)

    def test_case_763_changes_at_42_st_not_past_it(self):
        index, change_from, change_to, walk_m, arrive = LINKED_CHANGE_CASE
        options = self.answer(index)
        rides = [[(leg["from"]["id"], leg["to"]["id"]) for leg in o["legs"] if leg["kind"] == "ride"] for o in options]
        shown = [(o["fare"]["total"], o["routes"], [r[0][1], r[1][0]], o["walk_m"],
                  datetime.fromtimestamp(o["arrive_at"], timetable.NEW_YORK).strftime("%H:%M"))
                 for o, r in zip(options, rides) if len(r) == 2]
        self.assertIn((3.0, ["E", "2"], [change_from, change_to], walk_m, arrive), shown)
        self.assertNotIn([PENN_STATION_E, PENN_STATION_2], [[r[0][1], r[1][0]] for r in rides if len(r) == 2])

    def test_no_option_only_costs_more(self):
        for index in (DOMINATED_CASE, *TRADE_OFF_CASES, IMPROVED_CASE[0], *NOT_COVERED_CASES):
            options = self.answer(index)
            self.assertEqual(planner._drop_dearer_twins(options), options, index)

    def test_bug_100_examples(self):
        late = self.station_answer(BEDFORD_PARK, EIGHTH_ST_NYU, datetime(2017, 7, 12, 23, 40, tzinfo=timetable.NEW_YORK))
        self.assertNotIn(["D", "N"], [o["routes"] for o in late])  # $6, a minute after D > Q for $3
        self.assertIn(["D", "Q"], [o["routes"] for o in late])
        saturday = self.station_answer(DEKALB_AV, JACKSON_AV, datetime(2017, 7, 15, 17, 45, tzinfo=timetable.NEW_YORK))
        self.assertEqual(saturday[0]["routes"], ["Q", "2"])  # one fare leads; R > walk > 2 stays as the R backup
