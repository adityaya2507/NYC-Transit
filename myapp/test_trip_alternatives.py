"""CL-06 / BUG-01: the timed planner offers a real second choice of line, not just the fastest one.

Clark St (the 2 and 3 only) to Lucky Strike on W 42nd St used to give one card. Skipping "the 2"
just found the same trip on the 3, and the A/C from High St, a 5-minute walk away, was never
searched. Planned on the bundled 2017 subway timetable with no live data, so answers are deterministic.
"""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import accessibility, buses, planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
LUCKY_STRIKE_W42 = (40.7601, -73.9990)
WED = 12  # July 2017
TWO_THREE, A_C = {"2", "3"}, {"A", "C"}


def first_ride(option):
    return next(leg for leg in option["legs"] if leg["kind"] == "ride")


class TripAlternativesTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        buses.current(wait_seconds=60)
        cls.clark = next(sid for sid, s in tr._stations().items() if s["name"] == "Clark St")

    def plan(self, hour, minute=0, **kw):
        when = datetime(2017, 7, WED, hour, minute, tzinfo=NY)
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "_blocked_stations", return_value=(set(), True)):
            return planner.plan_timed(start=self.clark, goal_point=LUCKY_STRIKE_W42, depart=when,
                                      live=False, table=self.table, **kw)

    def test_clark_st_to_w42_offers_the_2_3_and_the_a_c(self):
        for hour, minute in [(8, 30), (12, 0), (18, 30)]:
            with self.subTest(f"{hour:02}:{minute:02}"):
                result = self.plan(hour, minute)
                options = result["options"]
                self.assertGreaterEqual(len(options), 2, [o["routes"] for o in options])
                boards = [{first_ride(o)["route"], *first_ride(o)["also"]} for o in options]
                self.assertTrue(any(b & TWO_THREE for b in boards), boards)
                self.assertTrue(any(b & A_C for b in boards), boards)

    def test_the_a_c_option_starts_with_the_walk_to_high_st(self):
        result = self.plan(12)
        option = next(o for o in result["options"] if first_ride(o)["route"] in A_C)
        walk = option["legs"][0]
        self.assertEqual(walk["kind"], "walk")
        self.assertEqual(walk["how"], tr.WALK_OUTSIDE)
        self.assertEqual(walk["from"]["id"], self.clark)
        self.assertEqual(walk["to"]["name"], "High St")
        self.assertEqual(first_ride(option)["from"]["id"], walk["to"]["id"])
        self.assertLessEqual(walk["minutes"] * 60, planner.NEARBY_START_WALK_SECONDS)
        self.assertGreaterEqual(option["leave_at"], datetime(2017, 7, WED, 12, tzinfo=NY).timestamp() - 60)
        self.assertLess(first_ride(option)["depart"], first_ride(option)["arrive"])

    def test_the_second_line_is_never_much_slower(self):
        options = self.plan(12)["options"]
        fastest = min(o["minutes"] for o in options)
        for o in options:
            self.assertLessEqual(o["minutes"], fastest + planner.MAX_SLACK_SECONDS / 60, o["routes"])

    def test_a_short_walk_limit_keeps_the_rider_at_their_station(self):
        result = self.plan(12, max_walk_m=200)
        for o in result["options"]:
            self.assertEqual(first_ride(o)["from"]["id"], self.clark, o["routes"])

    def test_step_free_never_walks_to_a_station_without_step_free_access(self):
        result = self.plan(12, step_free=True)
        for o in (result or {}).get("options", []):
            board = first_ride(o)["from"]["id"]
            if board != self.clark:
                self.assertTrue(tr.is_step_free(board), o["routes"])

    def plan_step_free_with_high_st_accessible(self, blocked):
        """Clark St and High St made step-free (in the data neither is, so the real case can't
        exercise this), High St's elevator out or not: the CL-12 checks must cover walk starts."""
        real = tr.is_step_free
        high_st = next(sid for sid, s in tr._stations().items() if s["name"] == "High St")
        step_free = lambda sid: sid in (self.clark, high_st) or real(sid)
        when = datetime(2017, 7, WED, 12, tzinfo=NY)
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(tr, "is_step_free", side_effect=step_free), \
                patch.object(planner, "_blocked_stations", return_value=(set(blocked(high_st)), True)):
            result = planner.plan_timed(start=self.clark, goal_point=LUCKY_STRIKE_W42, depart=when,
                                        live=False, table=self.table, step_free=True)
        return high_st, (result or {}).get("options", [])

    def test_step_free_walk_start_to_an_accessible_station_is_offered_and_graded(self):
        high_st, options = self.plan_step_free_with_high_st_accessible(lambda sid: ())
        from_high_st = [o for o in options if first_ride(o)["from"]["id"] == high_st]
        self.assertTrue(from_high_st, [o["routes"] for o in options])  # the control: the path is exercised
        for o in from_high_st:
            self.assertIn("accessibility", o)
            self.assertNotEqual(o["accessibility"]["status"], accessibility.NOT_STEP_FREE)

    def test_step_free_never_walks_to_a_station_whose_elevator_is_out(self):
        high_st, options = self.plan_step_free_with_high_st_accessible(lambda sid: {sid})
        for o in options:
            used = {sid for leg in o["legs"] for end in ("from", "to", "at")
                    if (sid := (leg.get(end) or {}).get("id"))}
            self.assertNotIn(high_st, used, o["routes"])

    def test_the_fastest_card_says_2_or_3(self):
        fastest = self.plan(12)["options"][0]
        self.assertTrue({first_ride(fastest)["route"], *first_ride(fastest)["also"]} >= TWO_THREE)


class SuspendedLineTests(SimpleTestCase):
    """A suspended line is only used when nothing else gets there (journey check, CL-17).

    168 St-Washington Hts is a 1 station. With the 1 suspended, the first search finds nothing, so the
    planner falls back to allowing it. The CL-06 nearby-station search then finds the C from 163 St,
    a short walk away, so the trip on the suspended 1 must go."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        buses.current(wait_seconds=60)

    def test_no_suspended_line_when_a_nearby_station_avoids_it(self):
        when = datetime(2017, 7, WED, 9, 59, tzinfo=NY)
        problems = {"1": "Suspended", "D": "Suspended", "4": "Delays"}
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "_blocked_stations", return_value=(set(), True)):
            result = planner.plan_timed(start="302", goal="156", depart=when, problems=problems,
                                        live=False, table=self.table)
        rides = [[leg["route"] for leg in o["legs"] if leg["kind"] == "ride"] for o in result["options"]]
        self.assertTrue(rides, "no trip at all")
        self.assertFalse([r for r in rides if {"1", "D"} & set(r)], rides)
