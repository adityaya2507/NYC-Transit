"""CL-91: a train too late for the goal is left. Once RAPTOR knows a trip to the goal, a train that reaches a stop no
earlier than that trip can't give a better trip there or anywhere further along, and nor can a later train of the
same pattern, as long as its times never step back along the stops (every timetable pattern; a live feed may not).
The scan used to ride such a train to the end of the line and board trains that left too late; it now leaves them.
Answers are unchanged: the randomised comparison below runs every network with the shortcut on and off."""
import random

from django.test import SimpleTestCase

from myapp import router

H = 3600


class _Visits(list):
    """A route's stop list that counts how many times the scan reads it."""

    def __init__(self, stops):
        super().__init__(stops)
        self.reads = 0

    def __getitem__(self, i):
        self.reads += 1
        return super().__getitem__(i)


def _line(name, stops, first=7 * H, trips=4, gap=600, step=120, direction="N"):
    return router.Route(name, direction, stops, [i * step for i in range(len(stops))],
                        [first + n * gap for n in range(trips)])


def _rides(journeys):
    return [[(p[1].route, p[3], p[4]) for p in j["parts"] if p[0] == "ride"] for j in journeys]


class LateTrainsAreLeft(SimpleTestCase):

    def test_a_train_past_the_goal_time_is_not_ridden_to_the_end_of_its_line(self):
        # Round 1: A from S reaches G at 07:04. Round 2 changes at P to the slow line B, which reaches its stop T1 at
        # 07:05, already later than the trip found: nothing further along B can help, so the scan leaves the train.
        tail = [f"T{n}" for n in range(1, 41)]
        a = _line("A", ["S", "P", "G"])
        b = _line("B", ["P"] + tail, first=7 * H + 240, step=60)
        counted = b.stops = _Visits(b.stops)
        journeys = router.raptor([a, b], router.index_routes([a, b]), {}, [("S", 0)], {"G": 0}, 7 * H)
        self.assertEqual(_rides(journeys), [[("A", 0, 2)]])
        self.assertLessEqual(counted.reads, 3)  # P, T1, then left; before CL-91 all 41 stops were read

    def test_a_train_that_leaves_too_late_is_not_boarded(self):
        a = _line("A", ["S", "P", "G"])
        # B leaves P at 07:10, after A gets to G (07:04). Not boarded, so the scan ends after P (CL-90's end).
        b = _line("B", ["P"] + [f"T{n}" for n in range(1, 41)], first=7 * H + 600)
        counted = b.stops = _Visits(b.stops)
        journeys = router.raptor([a, b], router.index_routes([a, b]), {}, [("S", 0)], {"G": 0}, 7 * H)
        self.assertEqual(_rides(journeys), [[("A", 0, 2)]])
        self.assertLessEqual(counted.reads, 2)  # P and T1; before CL-91 the late train was boarded and all 41 read

    def test_an_earlier_train_boarded_further_on_still_counts(self):
        # Two starts on line C: from S the rider only catches the 07:30 train, too late for the goal found by A; from Q,
        # further on, the 07:00 train. Leaving the late train at S must not stop the scan from boarding at Q.
        a = _line("A", ["S0", "G"], step=1500, trips=1)  # S0 -> G, arrives 07:25
        c = _line("C", ["S", "P", "Q", "R", "G"], trips=4, gap=1800)
        routes = [a, c]
        starts = [("S0", 0), ("S", 1200), ("Q", 0)]
        journeys = router.raptor(routes, router.index_routes(routes), {}, starts, {"G": 0}, 7 * H)
        self.assertEqual(_rides(journeys), [[("C", 2, 4)]])
        self.assertEqual(journeys[0]["arrive"], 7 * H + 480)

    def test_a_pattern_whose_times_step_back_is_ridden_on(self):
        # A live train whose feed has it reach R before Q. A gets to G at 07:20. The live train leaves P at 07:12 and is
        # at Q at 07:27, later than that, but at R at 07:17, and R is 2 min from the goal: 07:19 beats A.
        a = _line("A", ["S", "P", "G"], step=600, trips=1)
        live = router.Route("L", "N", ["P", "Q", "R"], [0, 900, 300], [7 * H + 720], live=True)
        routes = [a, live]

        def search():
            return router.raptor(routes, router.index_routes(routes), {}, [("S", 0)], {"G": 0, "R": 120}, 7 * H)

        journeys = search()
        self.assertFalse(live.steady)
        self.assertEqual([(j["arrive"] - 7 * H, r) for j, r in zip(journeys, _rides(journeys))],
                         [(1200, [("A", 0, 2)]), (1140, [("A", 0, 1), ("L", 0, 2)])])
        live.steady = True  # wrongly taken as steady, the train would be left at Q and the quicker trip lost
        self.assertEqual(len(search()), 1)


class SameAnswersWithAndWithout(SimpleTestCase):
    """Random networks with repeated stops, closures, live trains with times that step back, free routes, no-pickup
    and no-dropoff stops and walks: the search answers the same with the shortcut on (`steady` worked out) and off
    (`steady=False` on every route)."""

    NETWORKS = 1000

    def network(self, rnd):
        stations = [f"s{n}" for n in range(rnd.randint(6, 18))]
        routes = []
        for n in range(rnd.randint(2, 9)):
            stops = rnd.sample(stations, rnd.randint(2, min(8, len(stations))))
            if rnd.random() < .15:
                stops.append(stops[0])  # a loop back to where it started
            offsets, t = [], 0
            for _ in stops:
                offsets.append(t)
                t += rnd.randint(30, 400)
            live = rnd.random() < .2
            if live and rnd.random() < .5:
                rnd.shuffle(offsets)
                offsets[0] = 0
            starts = sorted(rnd.sample(range(7 * H, 8 * H, 30), rnd.randint(1, 1 if live else 6)))
            kw = {}
            if rnd.random() < .2:
                kw["no_pickup"] = frozenset(rnd.sample(range(len(stops)), 1))
            if rnd.random() < .2:
                kw["no_dropoff"] = frozenset(rnd.sample(range(len(stops)), 1))
            routes.append(router.Route(f"R{n % 5}", rnd.choice("NS"), stops, offsets, starts, live=live,
                                       free=rnd.random() < .1, **kw))
        walks = {}
        for _ in range(rnd.randint(0, 10)):
            a, b = rnd.sample(stations, 2)
            walks.setdefault(a, []).append((b, rnd.randint(1, 12), rnd.choice([True, False])))
        starts = [(s, rnd.randint(0, 900)) for s in rnd.sample(stations, rnd.randint(1, 3))]
        goals = {s: rnd.randint(0, 600) for s in rnd.sample(stations, rnd.randint(1, 3))}
        closed = {"R1": set(rnd.sample(stations, 2))} if rnd.random() < .2 else None
        options = dict(street_walks=rnd.random() < .7, closed_stops=closed, goal_by_street_walk=rnd.random() < .7,
                       boardable=(lambda sid, bad=set(rnd.sample(stations, 1)): sid not in bad) if rnd.random() < .2 else None)
        return routes, walks, starts, goals, options

    def test_random_networks(self):
        rnd = random.Random(91)
        found = 0
        for case in range(self.NETWORKS):
            routes, walks, starts, goals, options = self.network(rnd)
            answers = []
            for shortcut in (True, False):
                for r in routes:
                    r.steady = None if shortcut else False
                serving = router.index_routes(routes)
                answers.append(repr(router.raptor(routes, serving, walks, starts, goals, 7 * H, router.Options(**options))))
            self.assertEqual(answers[0], answers[1], f"network {case}")
            found += answers[0] != "[]"
        self.assertGreater(found, self.NETWORKS // 3)
