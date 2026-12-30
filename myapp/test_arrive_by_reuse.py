"""CL-78 (CX-52 on #276): arrive-by searches without repeated work, and with the same answers.

The latest-departure binary search skips a probe that an earlier probe's on-time trip already answers (that trip
sets off at or after the probe, so it's still there to catch), and the base search at the chosen departure reuses
the probe's result when it was run. Neither may change what the rider is shown.
"""
import random
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, router, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
HEADWAY = 600  # the fake line below leaves every 10 minutes
RIDE = 1500  # and takes 25 minutes


def plain_latest_departure(run, target, earliest, options, proven_until=None):
    """The binary search as it was before CL-78: every probe is a search."""
    low, high = earliest, target
    ok = None
    for _ in range(planner.ARRIVE_BY_STEPS):
        mid = (low + high) // 2
        found = run(mid, options)
        if found and min(j["arrive"] for j in found) <= target:
            ok, low = mid, mid
        else:
            high = mid
    return ok


def fake_line(offset):
    """run(at, options) for one line leaving at offset + k * HEADWAY: the next train, with a 2-minute walk to it."""
    calls = []

    def run(at, options):
        calls.append(at)
        walk = 120
        board = offset + -(-(at + walk - offset) // HEADWAY) * HEADWAY
        return [{"arrive": board + RIDE, "leave": board - walk}]
    return run, calls


class LatestDepartureTests(SimpleTestCase):
    def test_same_departure_as_the_plain_search_with_fewer_searches(self):
        rnd = random.Random(78)
        fewer = 0
        for _ in range(200):
            offset = rnd.randrange(HEADWAY)
            target = rnd.randrange(30000, 80000)
            earliest = target - planner.ARRIVE_BY_WINDOW_SECONDS
            plain_run, plain_calls = fake_line(offset)
            run, calls = fake_line(offset)
            expected = plain_latest_departure(plain_run, target, earliest, None)
            got = planner._latest_departure(run, target, earliest, None, lambda j: j["leave"])
            self.assertEqual(got, expected)
            self.assertLessEqual(len(calls), len(plain_calls))
            fewer += len(calls) < len(plain_calls)
        self.assertGreater(fewer, 150)  # most deadlines need fewer searches

    def test_a_trip_that_proves_nothing_leaves_every_probe_to_a_search(self):
        run, calls = fake_line(0)
        target = 36000
        planner._latest_departure(run, target, target - planner.ARRIVE_BY_WINDOW_SECONDS, None, lambda j: None)
        self.assertEqual(len(calls), planner.ARRIVE_BY_STEPS)

    def test_a_late_trip_proves_nothing(self):
        """Only trips that make the deadline count: a late one from an early probe mustn't skip anything."""
        late = [{"arrive": 10 ** 6, "leave": 10 ** 6}]
        calls = []
        run = lambda at, options: calls.append(at) or late
        self.assertIsNone(planner._latest_departure(run, 36000, 25200, None, lambda j: j["leave"]))
        self.assertEqual(len(calls), planner.ARRIVE_BY_STEPS)

    def test_a_trip_leaving_before_the_probe_proves_nothing_beyond_it(self):
        """A journey that 'leaves' before the probe (a walk-only answer, say) can't vouch for later departures."""
        calls = []
        run = lambda at, options: calls.append(at) or [{"arrive": at, "leave": at - 60}]
        target = 36000
        planner._latest_departure(run, target, target - planner.ARRIVE_BY_WINDOW_SECONDS, None, lambda j: j["leave"])
        self.assertEqual(len(calls), planner.ARRIVE_BY_STEPS)


class PlanTimedReuseTests(SimpleTestCase):
    """The real planner on the 2017 test timetable: same answers, no search asked twice within a request."""

    ASKS = [
        dict(start="317", goal="338"),  # the 1 train in Manhattan
        dict(start="454", goal="276"),  # across boroughs, with changes
        dict(start="302", goal="154", step_free=True),
        dict(start="275", goal="370"),
    ]
    DEADLINES = [datetime(2017, 7, 12, h, m, tzinfo=timetable.NEW_YORK) for h, m in ((9, 0), (18, 20), (23, 40))]

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, ask, deadline, plain=False):
        keys = []
        original = router.raptor

        def track(routes, serving, walks, starts, goals, depart, options=None):
            keys.append((depart, id(options), id(starts), id(walks)))
            return original(routes, serving, walks, starts, goals, depart, options)
        patches = [patch("myapp.timetable.current", return_value=self.table),
                   patch.object(timetable, "downloads_allowed", return_value=False),
                   patch.object(planner, "EXTRA_SEARCH_BUDGET_SECONDS", 10 ** 6),  # the same searches every time
                   patch.object(planner, "_blocked_stations", return_value=(set(), True)),
                   patch.object(router, "raptor", track)]
        if plain:
            patches.append(patch.object(planner, "_latest_departure", plain_latest_departure))
        for p in patches:
            p.start()
        try:
            answer = planner.plan_timed(arrive_by=deadline, live=False, table=self.table, **ask)
        finally:
            for p in reversed(patches):
                p.stop()
        return answer, keys

    def test_answers_are_unchanged_with_fewer_searches_and_none_repeated(self):
        saved = 0
        for ask in self.ASKS:
            for deadline in self.DEADLINES:
                with self.subTest(ask=ask, deadline=deadline):
                    answer, keys = self.plan(ask, deadline)
                    before, plain_keys = self.plan(ask, deadline, plain=True)
                    self.assertEqual(answer, before)
                    self.assertEqual(len(keys), len(set(keys)), "a search was asked twice in one request")
                    self.assertLessEqual(len(keys), len(plain_keys))
                    saved += len(plain_keys) - len(keys)
        self.assertGreaterEqual(saved, len(self.ASKS))  # 9 of 192 on these 12 at the time of writing

    def test_a_trip_leaving_now_is_not_reused_across_requests(self):
        deadline = self.DEADLINES[0]
        first, _ = self.plan(self.ASKS[0], deadline)
        _, keys = self.plan(self.ASKS[0], deadline)
        self.assertTrue(keys)  # the second request searches again
        self.assertTrue(first["options"])
