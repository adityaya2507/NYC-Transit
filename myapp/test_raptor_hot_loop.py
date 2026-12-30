"""CL-88: planning time after the routing queue. RAPTOR visits about a million stops per trip and asked the stop filter
(`Options.boardable`) up to twice at each, even with no filter set (an always-true default); on step-free trips every
call looked the station up again. Account 1's paired replay on #3 measured the queue at a median 0.324 s per matrix case
against 0.236 s on `main`. The filter is now asked once per stop visited, not at all when there is none, and a
step-free request answers each station once. Answers are unchanged (2,150 matrix cases, byte for byte)."""
from collections import Counter
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, planner, router, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
H = 3600


def _line(name, stops, first=7 * H, trips=4, gap=600):
    return router.Route(name, "N", stops, [i * 120 for i in range(len(stops))], [first + n * gap for n in range(trips)])


class StopFilterCalls(SimpleTestCase):
    """Synthetic network: the filter's answers and the number of times it's asked."""

    def setUp(self):
        self.routes = [_line("A", ["S", "P", "Q", "R", "G"]), _line("B", ["P", "X", "G"], first=7 * H + 300)]
        self.serving = router.index_routes(self.routes)

    def search(self, boardable=None):
        return router.raptor(self.routes, self.serving, {}, [("S", 0)], {"G": 0}, 7 * H,
                             router.Options(boardable=boardable))

    def test_asked_once_each_time_a_stop_is_scanned(self):
        asked = Counter()
        self.search(lambda sid: asked.update([sid]) or True)
        # Round 1 scans A from S; round 2 scans A again from P and B from P (P, X, G); round 3 scans B from X. So S is
        # scanned once, Q and R twice (A, A), P three times (A, A, B), X twice (B, B) and G four times. Before CL-88
        # a stop reached on a train was asked twice in that scan (to get off, then to board): G 5, P 4, Q 3, R 3, X 3.
        self.assertEqual(dict(asked), {"S": 1, "P": 3, "Q": 2, "R": 2, "X": 2, "G": 4})

    def test_no_filter_and_an_always_true_filter_give_the_same_trips(self):
        self.assertEqual(repr(self.search()), repr(self.search(lambda sid: True)))

    def test_a_filtered_stop_is_neither_boarded_nor_left(self):
        journeys = self.search(lambda sid: sid != "P")
        rides = [[p[1].route for p in j["parts"] if p[0] == "ride"] for j in journeys]
        self.assertEqual(rides, [["A"]])  # B is boarded only at P
        unfiltered = [[p[1].route for p in j["parts"] if p[0] == "ride"] for j in self.search()]
        self.assertIn(["A"], unfiltered)


class RememberedCheck(SimpleTestCase):
    def test_each_station_is_checked_once(self):
        asked = Counter()
        check = planner._remembered(lambda sid: asked.update([sid]) or sid != "B")
        self.assertEqual([check(s) for s in "ABABCA"], [True, False, True, False, True, True])
        self.assertEqual(asked, Counter({"A": 1, "B": 1, "C": 1}))

    def test_answers_are_true_or_false(self):
        check = planner._remembered(lambda sid: None if sid == "N" else "yes")
        self.assertIs(check("N"), False)
        self.assertIs(check("Y"), True)


class StepFreeRequest(SimpleTestCase):
    """A step-free trip on the 2017 test timetable: 1 Av (L) to 137 St-City College."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        buses.current(wait_seconds=120)

    def test_each_station_looked_up_once_per_request(self):
        looked_up = Counter()
        original = tr.is_step_free

        def counting(sid):
            looked_up[sid] += 1
            return original(sid)
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch("myapp.planner._blocked_stations", return_value=(set(), True)), \
                patch.object(tr, "is_step_free", counting):
            answer = planner.plan_timed(start="119", goal="305", step_free=True, live=False,
                                        depart=datetime(2017, 7, 12, 10, 0, tzinfo=NY))
        self.assertTrue(answer["options"])
        # A few lookups outside the search (start and end platforms, passages) are fine; before CL-88 the search
        # itself asked again at every stop it passed, thousands of times for the busiest stations.
        self.assertLess(max(looked_up.values()), 10, looked_up.most_common(3))
