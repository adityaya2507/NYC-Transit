"""CL-81 / BUG-107: arrive-by trips leave as late as they can, and one with fewer changes isn't lost.

CL-80's check (docs/cl80-arrive-by-step-free) found that with a deadline every search after the first runs from the
first trip's latest departure and returns the earliest arrival after it. So alternatives set off earlier than needed
(the Q from 34 St-Herald Sq at 17:05:36 to be at Parkside Av by 17:45, though the 17:11:36 makes it), and a trip with
fewer changes that must leave a little earlier was late from there and dropped (Gun Hill Rd -> Queensboro Plaza).
"""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, router, timetable
from myapp import transit as tr

NY = timetable.NEW_YORK
FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
HEADWAY = 600
CHANGE = 180
no_change = lambda sid, same: CHANGE


def line(name, stops, offsets, first, count=12, direction="N"):
    return router.Route(route=name, direction=direction, stops=stops, offsets=offsets,
                        starts=[first + k * HEADWAY for k in range(count)])


def ride(r, trip, i, j):
    return ("ride", r, trip, i, j)


def journey(parts, final_walk=0):
    return {"parts": parts, "final_walk": final_walk, "rides": sum(p[0] == "ride" for p in parts),
            "arrive": router._arrival(parts) + final_walk, "goal": "z"}


class LeaveByTests(SimpleTestCase):
    def test_one_train_moves_to_the_latest_that_makes_it(self):
        a = line("A", ["s", "z"], [0, 1500], 36000)
        start = ("start", "s", 60, 36000 - 60)
        j = journey([start, ride(a, 0, 0, 1)], final_walk=120)
        target = 36000 + 3 * HEADWAY + 1500 + 120  # the 4th train, with the walk after it, is exactly on time
        moved = router.leave_by(j, target, no_change, [a], {"s": [(0, 0)]})
        self.assertEqual(moved["parts"][1][2], 3)
        self.assertEqual(moved["arrive"], target)
        self.assertEqual(moved["parts"][0][3], 36000 + 3 * HEADWAY - 60)  # the walk to it moves too
        self.assertEqual(j["parts"][1][2], 0)  # the journey given is left as it was (a search may reuse it)

    def test_a_connection_moves_with_the_last_train(self):
        a = line("A", ["s", "x"], [0, 900], 36000)
        b = line("B", ["x", "z"], [0, 600], 36000 + 900 + CHANGE)  # B leaves CHANGE after each A arrives
        j = journey([("start", "s", 0, 36000), ride(a, 0, 0, 1), ride(b, 0, 0, 1)])
        target = 36000 + 2 * HEADWAY + 900 + CHANGE + 600
        moved = router.leave_by(j, target, no_change, [a, b], {"s": [(0, 0)], "x": [(1, 0)]})
        self.assertEqual(moved["parts"][2][2], 2)  # the B two trains later...
        # ...and the A that makes it, with CL-37's spare: one train before the matching A, which leaves no spare
        self.assertEqual(moved["parts"][1][2], 1)
        self.assertLessEqual(moved["arrive"], target)

    def test_a_later_last_train_with_the_same_start_is_not_taken(self):
        """Codex on #295: A runs once (10:00 s -> 10:15 x); B x -> z takes 10 min at 10:20, 10:30, 10:40. By 10:50,
        moving B to 10:40 keeps the 10:00 start and only adds a 20-minute wait at x: the original stays."""
        a = router.Route(route="A", direction="N", stops=["s", "x"], offsets=[0, 900], starts=[36000])
        b = router.Route(route="B", direction="N", stops=["x", "z"], offsets=[0, 600], starts=[37200, 37800, 38400])
        j = journey([("start", "s", 0, 36000), ride(a, 0, 0, 1), ride(b, 0, 0, 1)])
        self.assertEqual(j["arrive"], 37800)
        self.assertIs(router.leave_by(j, 39000, no_change, [a, b], {"s": [(0, 0)], "x": [(1, 0)]}), j)

    def test_a_late_trip_and_one_already_latest_are_unchanged(self):
        a = line("A", ["s", "z"], [0, 1500], 36000)
        j = journey([("start", "s", 0, 36000), ride(a, 2, 0, 1)])
        self.assertIs(router.leave_by(j, j["arrive"] - 1, no_change, [a], {}), j)  # late: not this function's job
        self.assertIs(router.leave_by(j, j["arrive"] + HEADWAY - 1, no_change, [a], {}), j)  # no later train makes it

    def test_a_suspended_stretch_is_not_ridden_by_the_moved_train(self):
        a = line("A", ["s", "m", "z"], [0, 600, 1500], 36000)
        j = journey([("start", "s", 0, 36000), ride(a, 0, 0, 2)])
        target = 36000 + 5 * HEADWAY + 1500
        self.assertIs(router.leave_by(j, target, no_change, [a], {}, closed_stops={"A": frozenset({"m"})}), j)


class FewerRidesEarlierTests(SimpleTestCase):
    def test_searches_from_before_the_late_trip_and_keeps_only_fewer_rides(self):
        a = line("A", ["s", "z"], [0, 3000], 36000)
        late = journey([("start", "s", 0, 36000 + HEADWAY), ride(a, 1, 0, 1)])  # 1 ride, a minute late
        target = late["arrive"] - 60
        three = {"rides": 3, "arrive": target - 240, "parts": late["parts"]}
        asked = []
        early = journey([("start", "s", 0, 36000), ride(a, 0, 0, 1)])

        def search(at):
            asked.append(at)
            return [early, three]
        got = planner._fewer_rides_earlier([late, three], target, 36000 + HEADWAY, 30000, search, lambda: True)
        self.assertEqual(got, [early])
        self.assertEqual(asked, [36000])  # the train before, not just a minute earlier

    def test_nothing_when_no_late_trip_has_fewer_rides_or_the_budget_is_spent(self):
        a = line("A", ["s", "z"], [0, 3000], 36000)
        late = journey([("start", "s", 0, 36000 + HEADWAY), ride(a, 1, 0, 1)])
        on_time = {"rides": 1, "arrive": late["arrive"] - 600, "parts": late["parts"]}
        never = lambda at: self.fail("searched")
        self.assertEqual(planner._fewer_rides_earlier([late, on_time], late["arrive"] - 60, 36000, 0, never, lambda: True), [])
        three = {"rides": 3, "arrive": late["arrive"] - 600, "parts": late["parts"]}
        self.assertEqual(planner._fewer_rides_earlier([late, three], late["arrive"] - 60, 36000, 0, never, lambda: False), [])

    def test_never_looks_back_further_than_allowed(self):
        a = line("A", ["s", "z"], [0, 3000], 36000)
        late = journey([("start", "s", 0, 36000 + 4 * HEADWAY), ride(a, 4, 0, 1)])
        three = {"rides": 3, "arrive": late["arrive"] - 2 * HEADWAY, "parts": late["parts"]}
        never = lambda at: self.fail("searched")
        depart = 36000 + 4 * HEADWAY
        with patch.object(planner, "ARRIVE_BY_FEWER_RIDES_SECONDS", planner.ARRIVE_BY_FEWER_RIDES_STEP_SECONDS - 1):
            self.assertEqual(planner._fewer_rides_earlier([late, three], late["arrive"] - 60, depart, 0, never,
                                                          lambda: True), [])


    def test_steps_back_when_the_train_before_is_out_of_reach(self):
        """The late trip's first train is 20 min after the one before (out of the 15 min looked at), so the search
        steps back by its lateness or ARRIVE_BY_FEWER_RIDES_STEP_SECONDS instead (39 Av -> Allerton Av)."""
        a = router.Route(route="A", direction="N", stops=["s", "z"], offsets=[0, 3000], starts=[36000, 37200])
        late = journey([("start", "s", 0, 37200), ride(a, 1, 0, 1)])
        target = late["arrive"] - 60
        three = {"rides": 3, "arrive": target - 30, "parts": late["parts"]}
        asked = []
        planner._fewer_rides_earlier([late, three], target, 37200, 0, lambda at: asked.append(at) or [], lambda: True)
        self.assertEqual(asked[0], 37200 - planner.ARRIVE_BY_FEWER_RIDES_STEP_SECONDS)
        self.assertEqual(len(asked), 1)  # nothing late came back: no more searches


class PlanTimedArriveByTests(SimpleTestCase):
    """The real planner on the 2017 test timetable, offline."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, start, goal, deadline, **kw):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "EXTRA_SEARCH_BUDGET_SECONDS", 10 ** 6), \
                patch.object(planner, "_blocked_stations", return_value=(set(), True)):
            return planner.plan_timed(start=start, goal=goal, arrive_by=deadline, live=False, table=self.table,
                                      avoid=("bus",), **kw)

    @staticmethod
    def clock(epoch):
        return datetime.fromtimestamp(epoch, NY).strftime("%H:%M:%S")

    def test_the_q_from_herald_sq_leaves_as_late_as_it_can(self):
        deadline = datetime(2017, 7, 15, 17, 45, tzinfo=NY)  # Sat
        options = self.plan("318", "43", deadline)["options"]  # 34 St-Penn Station -> Parkside Av
        q = [o for o in options if [l["route"] for l in o["legs"] if l["kind"] == "ride"] == ["Q"]]
        self.assertTrue(q)
        self.assertEqual(self.clock(q[0]["leave_at"]), "17:11:36")  # was 17:05:36, arriving 17:35
        self.assertLessEqual(q[0]["arrive_at"], deadline.timestamp())

    def test_a_trip_with_one_change_fewer_is_offered(self):
        deadline = datetime(2017, 7, 12, 13, 0, tzinfo=NY)  # Wed
        options = self.plan("421", "461", deadline)["options"]  # Gun Hill Rd -> Queensboro Plaza
        self.assertTrue(options)
        two = [o for o in options if sum(l["kind"] == "ride" for l in o["legs"]) == 2]
        self.assertTrue(two, [self.clock(o["leave_at"]) for o in options])  # was only 2 > 5 > W
        self.assertLessEqual(two[0]["arrive_at"], deadline.timestamp())
        self.assertEqual(self.clock(two[0]["leave_at"]), "11:52:30")

    def test_every_option_is_on_time_and_none_could_simply_leave_later(self):
        """Over a few journeys and deadlines: no option is late, and none is beaten by another that leaves at least a
        minute later on the same first line, arriving no later with no more rides (CL-80's 'dominated', narrowed to
        the same first line: a different one is the backup kept on purpose)."""
        asks = [("318", "43"), ("421", "461"), ("6", "423"), ("454", "276"), ("12", "135"), ("100", "204")]
        for start, goal in asks:
            for deadline in (datetime(2017, 7, 12, 9, 0, tzinfo=NY), datetime(2017, 7, 12, 23, 40, tzinfo=NY)):
                with self.subTest(start=start, goal=goal, deadline=deadline):
                    answer = self.plan(start, goal, deadline)
                    if answer.get("arrive_by_missed"):
                        continue
                    options = answer["options"]
                    first = lambda o: next(l["route"] for l in o["legs"] if l["kind"] == "ride")
                    rides = lambda o: sum(l["kind"] == "ride" for l in o["legs"])
                    for o in options:
                        self.assertLessEqual(o["arrive_at"], deadline.timestamp())
                        for p in options:
                            if p is o or first(p) != first(o):
                                continue
                            self.assertFalse(p["leave_at"] >= o["leave_at"] + 60 and p["arrive_at"] <= o["arrive_at"]
                                             and rides(p) <= rides(o) and p["walk_m"] <= o["walk_m"],
                                             f"{self.clock(o['leave_at'])} beaten by {self.clock(p['leave_at'])}")

    def test_step_free_options_stay_step_free(self):
        deadline = datetime(2017, 7, 12, 9, 0, tzinfo=NY)
        ends = set(tr._siblings("302")) | set(tr._siblings("154"))  # the rider's own ends (not step-free here)
        answer = self.plan("302", "154", deadline, step_free=True)
        self.assertTrue(answer["options"])
        for o in answer["options"]:
            for leg in o["legs"]:
                if leg["kind"] == "ride":
                    for sid in (leg["from"]["id"], leg["to"]["id"]):
                        self.assertTrue(sid in ends or tr.is_step_free(sid), sid)
