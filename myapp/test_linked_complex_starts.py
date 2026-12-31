"""CL-71 (BUG-97): from a station whose complex has members with other names (74 St-Broadway and Jackson
Hts-Roosevelt Av, Lexington Av/53 St and 51 St, 168 St-Washington Hts and 168 St), the timed planner walked a
passage only after a ride. So it rode the 7 one stop to 69 St and walked outside to the E, instead of taking the
passage to the E at Jackson Hts. Planned on the bundled 2017 subway timetable, like test_passages."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
BROADWAY_74, JACKSON_HTS, FIVE_AV_53 = "454", "267", "276"
LEX_53, ST_51, WHITLOCK = "275", "401", "370"
WASHINGTON_HTS_168, ST_168, ST_116_ACE = "302", "148", "154"
WHEN = datetime(2017, 7, 12, 10, 0, tzinfo=NY)


class PassageStartsTests(SimpleTestCase):
    def test_the_other_members_through_the_passage_at_the_mta_change_time(self):
        walks = tr._graph()[2]
        found = dict(planner._passage_starts([(BROADWAY_74, 0)], walks))
        minutes = next(m for other, m, inside in walks[BROADWAY_74] if other == JACKSON_HTS and inside)
        self.assertEqual(found, {JACKSON_HTS: minutes * 60})

    def test_never_a_street_walk_or_a_station_already_a_start(self):
        walks = {"a": [("b", 2.0, False), ("c", 3.0, True)]}
        with patch.object(tr, "same_complex", return_value=True):
            self.assertEqual(planner._passage_starts([("a", 0), ("c", 0)], walks), [])

    def test_step_free_only_to_a_working_step_free_member_with_time_for_the_elevators(self):
        walks = tr._graph()[2]
        found = dict(planner._passage_starts([(BROADWAY_74, 0)], walks, step_free=True))
        plain = dict(planner._passage_starts([(BROADWAY_74, 0)], walks))
        self.assertEqual(found[JACKSON_HTS], plain[JACKSON_HTS] + tr.STEP_FREE_CHANGE_SECONDS)
        self.assertEqual(planner._passage_starts([(BROADWAY_74, 0)], walks, step_free=True, blocked={JACKSON_HTS}), [])
        self.assertEqual(planner._passage_starts([(BROADWAY_74, 0)], walks, step_free=True, blocked={BROADWAY_74}), [])
        # 168 St-Washington Hts (the 1) isn't step-free: no step-free passage from it to the A/C
        self.assertEqual(planner._passage_starts([(WASHINGTON_HTS_168, 0)], walks, step_free=True), [])


class LinkedComplexTripTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, start, goal, **kw):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(start=start, goal=goal, start_name=tr.station_name(start),
                                      goal_name=tr.station_name(goal), depart=WHEN, live=False,
                                      table=self.table, **kw)["options"]

    def first_option(self, start, goal, **kw):
        options = self.plan(start, goal, **kw)
        self.assertTrue(options)
        return min(options, key=lambda o: o["arrive_at"])

    def assert_starts_inside_to(self, option, start, member):
        first = option["legs"][0]
        self.assertEqual(first["kind"], "walk", option["legs"])
        self.assertEqual((first["from"]["id"], first["to"]["id"]), (start, member))
        self.assertEqual(first["how"], tr.WALK_INSIDE)
        self.assertNotIn("entrance", first)  # no street, so no station entrance or exit
        self.assertNotIn("exit", first)
        ride = next(leg for leg in option["legs"] if leg["kind"] == "ride")
        self.assertEqual(ride["from"]["id"], member)

    def assert_no_street_walk(self, option):
        self.assertFalse([leg for leg in option["legs"] if leg["kind"] == "walk" and leg.get("how") == tr.WALK_OUTSIDE],
                         option["legs"])

    def test_74_st_to_5_av_53_st_takes_the_e_through_the_passage(self):
        # Before: the 7 one stop to 69 St, a 6.7 min walk outside, then the E, arriving 10:26 for $6
        best = self.first_option(BROADWAY_74, FIVE_AV_53)
        self.assert_starts_inside_to(best, BROADWAY_74, JACKSON_HTS)
        self.assert_no_street_walk(best)
        self.assertLessEqual(best["arrive_at"], int(datetime(2017, 7, 12, 10, 21, tzinfo=NY).timestamp()))
        self.assertEqual(best["fare"]["total"], 3.0)

    def test_lexington_av_53_st_to_whitlock_av_takes_the_6_from_51_st(self):
        # Before: the E one stop to 5 Av/53 St and a 6.9 min walk outside to 51 St, arriving 10:46:30 for $6. The
        # passage (3.8 min) just misses the 10:03 6, so the next one gets there at the same time, for one fare.
        best = self.first_option(LEX_53, WHITLOCK)
        self.assert_starts_inside_to(best, LEX_53, ST_51)
        self.assert_no_street_walk(best)
        self.assertLessEqual(best["arrive_at"], int(datetime(2017, 7, 12, 10, 46, 30, tzinfo=NY).timestamp()))
        self.assertEqual(best["fare"]["total"], 3.0)

    def test_168_st_washington_hts_to_116_st_takes_the_a_or_c_from_168_st(self):
        # Before: an 8 min walk outside to 163 St for the C, arriving 10:24
        best = self.first_option(WASHINGTON_HTS_168, ST_116_ACE)
        self.assert_starts_inside_to(best, WASHINGTON_HTS_168, ST_168)
        self.assert_no_street_walk(best)
        self.assertLessEqual(best["arrive_at"], int(datetime(2017, 7, 12, 10, 15, tzinfo=NY).timestamp()))

    def test_leave_time_counts_the_passage(self):
        best = self.first_option(BROADWAY_74, FIVE_AV_53)
        ride = next(leg for leg in best["legs"] if leg["kind"] == "ride")
        self.assertEqual(best["leave_at"], ride["depart"] - round(best["legs"][0]["minutes"] * 60))

    def test_no_ride_of_zero_stops(self):
        for start, goal in ((BROADWAY_74, FIVE_AV_53), (LEX_53, WHITLOCK), (WASHINGTON_HTS_168, ST_116_ACE)):
            for option in self.plan(start, goal):
                for leg in option["legs"]:
                    if leg["kind"] == "ride":
                        self.assertNotEqual(leg["from"]["id"], leg["to"]["id"], option["legs"])

    def test_step_free_never_uses_a_member_with_its_elevator_out(self):
        with patch.object(planner, "_blocked_stations", return_value=({JACKSON_HTS}, True)):
            options = self.plan(BROADWAY_74, FIVE_AV_53, step_free=True)
        for option in options:
            used = {(leg.get(end) or {}).get("id") for leg in option["legs"] for end in ("from", "to")}
            self.assertNotIn(JACKSON_HTS, used, option["legs"])

    def test_times_sq_to_191_st_during_1_train_work_walks_through_to_the_a(self):
        # test_shuttles' case: the 1 is closed 125 St-191 St on a Saturday, with shuttle buses. Before: 1 -> A ->
        # 168 St -> shuttle in 45 min ($3) or N -> street walk -> A in 44.6 min ($6). Now 36 min for $3.
        from myapp import test_shuttles as shuttle_tests
        case = shuttle_tests.PlannerTests("test_to_a_closed_station_by_train_then_shuttle_bus")
        shuttle_tests.PlannerTests.setUpClass()
        try:
            closed = shuttle_tests.PlannerTests.closed
            options = case.plan({"segments": {"1": closed}, "shuttles": {"1": closed}}, goal=shuttle_tests.gtfs("110"))["options"]
        finally:
            shuttle_tests.PlannerTests.tearDownClass()
            # setUpClass registered its database guard as a class cleanup, which only the test runner calls. Left
            # in place, it outlived this class and blocked every later TransactionTestCase in the same process.
            shuttle_tests.PlannerTests.doClassCleanups()
        from django.db import connections
        self.assertFalse(hasattr(connections["default"].cursor.wrapped, "wrapped"))  # only this class's own guard
        best = min(options, key=lambda o: o["arrive_at"])
        self.assertEqual(best["legs"][0]["how"], tr.WALK_INSIDE)
        self.assertEqual(best["legs"][1]["route"], "A")
        self.assertEqual(best["fare"]["total"], 3.0)
        self.assertLessEqual(best["arrive_at"] - best["leave_at"], 37 * 60)
        self.assertEqual({o["fare"]["total"] for o in options}, {3.0})
