"""CL-95 / BUG-112 part 1: a street walk that an untolled bus walk beat to a station is kept as "paid again".

`router.raptor` keeps one label per station and adds STREET_WALK_TOLL_SECONDS to a street walk between rides. A walk
via a bus stop carries no toll, so a slower bus walk took the station from a sooner street walk, and the trip that
walk led to was lost for good: Amsterdam Av/W 161 St -> Yellowstone Blvd/65 Av (Sat 17:45) lost A > F > Q23 (65.8 min)
to A > M5 > R (70.0 min), which pays twice as well. Such a walk is now kept apart, in the paid labels, and its trains
ride on in that state without taking any station from a one-fare trip. A paid trip is a round's answer only when it
gets there sooner than a trip that pays twice too, or STREET_WALK_TOLL_SECONDS sooner than a one-fare one."""
import random

from django.test import SimpleTestCase

from myapp import router

TEN = 10 * 3600
MIN = 60
BUS = router.BUS_WALK


def rides(journey):
    return [p[1].route for p in journey["parts"] if p[0] == "ride"]


def network(last_mode="bus", f_late=20, q_late=33):
    """From "s": the C to "c59" (10:08), a street walk to "f57" (10:10, tolled to 10:30). Or the M bus from "s" to
    "b2" (10:09) and a bus walk to "f57" (10:12, no toll), which takes the station. The F leaves "f57" at 10:11 and
    10:`f_late` for "q" (10 min); a walk to "qb" (1 min) and the Q from there at 10:23 and 10:`q_late` to "g" (10 min).
    With the Q a bus, M > F > Q changes to and from a bus twice: it pays twice too."""
    routes = [
        router.Route("C", "S", ["s", "c59"], [0, 8 * MIN], [TEN]),
        router.Route("M", "S", ["s", "b2"], [0, 9 * MIN], [TEN], mode="bus"),
        router.Route("F", "S", ["f57", "q"], [0, 10 * MIN], [TEN + 11 * MIN, TEN + f_late * MIN]),
        router.Route("Q", "S", ["qb", "g"], [0, 10 * MIN], [TEN + 23 * MIN, TEN + q_late * MIN], mode=last_mode),
    ]
    walks = {"c59": [("f57", 2, False)], "b2": [("f57", 3, BUS)],
             "q": [("qb", 1, BUS if last_mode == "bus" else True)]}
    return routes, router.index_routes(routes), walks


def search(street_walks=True, **kw):
    routes, serving, walks = network(**kw)
    return router.raptor(routes, serving, walks, [("s", 0)], {"g": 0}, TEN, router.Options(street_walks=street_walks))


class PaidLabelTests(SimpleTestCase):
    def test_the_quicker_trip_behind_a_bus_walk_is_found(self):
        # BUG-112's shape: C > F > Q (10:33, $6) against M > F > Q (10:43, which pays twice as well)
        quickest = search()[-1]
        self.assertEqual(rides(quickest), ["C", "F", "Q"])
        self.assertEqual(quickest["arrive"], TEN + 33 * MIN)
        walk = next(p for p in quickest["parts"] if p[0] == "walk")
        self.assertEqual((walk[1], walk[2], walk[5]), ("c59", "f57", False))

    def test_a_one_fare_trip_keeps_its_answer_unless_the_toll_is_saved(self):
        # The Q a subway line reached inside: M > F > Q is one fare, and C > F > Q only 10 min sooner
        quickest = search(last_mode="subway")[-1]
        self.assertEqual(rides(quickest), ["M", "F", "Q"])
        self.assertEqual(quickest["arrive"], TEN + 43 * MIN)

    def test_a_one_fare_trip_gives_way_when_the_toll_is_saved(self):
        # Later F and Q trains: one fare at 11:05, so C > F > Q (10:33) saves more than the toll
        quickest = search(last_mode="subway", f_late=35, q_late=55)[-1]
        self.assertEqual(rides(quickest), ["C", "F", "Q"])
        self.assertEqual(quickest["arrive"], TEN + 33 * MIN)

    def test_the_paid_train_takes_no_station_from_the_one_fare_trip(self):
        # The 10:11 F (paid) gets to "q" before the 10:20 F (one fare): the one-fare trip still gets its label there
        routes, serving, walks = network(last_mode="subway")
        found = router.raptor(routes, serving, walks, [("s", 0)], {"q": 0}, TEN)
        self.assertEqual(rides(found[-1]), ["M", "F"])
        self.assertEqual(found[-1]["arrive"], TEN + 30 * MIN)

    def test_a_one_fare_search_is_unchanged(self):
        self.assertEqual(search(street_walks=False), [])  # M > F > Q changes to and from a bus twice (CL-94)
        quickest = search(street_walks=False, last_mode="subway")[-1]
        self.assertEqual(rides(quickest), ["M", "F", "Q"])
        self.assertEqual(quickest["arrive"], TEN + 43 * MIN)

    def test_the_ordinary_train_takes_the_paid_one_over(self):
        # Paid and one-fare labels at "f57" both catch the 10:20 F (no 10:11 train): it rides as one fare
        routes = [
            router.Route("C", "S", ["s", "c59"], [0, 8 * MIN], [TEN]),
            router.Route("M", "S", ["s", "b2"], [0, 9 * MIN], [TEN], mode="bus"),
            router.Route("F", "S", ["f57", "g"], [0, 10 * MIN], [TEN + 20 * MIN]),
        ]
        walks = {"c59": [("f57", 2, False)], "b2": [("f57", 3, BUS)]}
        found = router.raptor(routes, router.index_routes(routes), walks, [("s", 0)], {"g": 0}, TEN)
        self.assertEqual(rides(found[-1]), ["M", "F"])


class RandomNetworkTests(SimpleTestCase):
    """Every journey the search gives, on 1,000 random networks with street, bus and inside walks, is one a rider can
    take: it starts at a start, each ride boards where the trip is and no earlier than it gets there, each walk is a
    walk the network has, and it ends at a goal at the time it says. Fewer rides first, each strictly sooner."""

    NETWORKS = 1000

    def network(self, rnd):
        stations = [f"s{n}" for n in range(rnd.randint(6, 16))]
        routes = []
        for n in range(rnd.randint(2, 9)):
            stops = rnd.sample(stations, rnd.randint(2, min(7, len(stations))))
            offsets, t = [], 0
            for _ in stops:
                offsets.append(t)
                t += rnd.randint(30, 400)
            starts = sorted(rnd.sample(range(7 * 3600, 8 * 3600, 30), rnd.randint(1, 6)))
            routes.append(router.Route(f"R{n}", rnd.choice("NS"), stops, offsets, starts,
                                       mode=rnd.choice(["subway", "subway", "bus"]), free=rnd.random() < .05))
        walks = {}
        for _ in range(rnd.randint(2, 14)):
            a, b = rnd.sample(stations, 2)
            walks.setdefault(a, []).append((b, rnd.randint(1, 12), rnd.choice([True, False, False, BUS])))
        starts = [(s, rnd.randint(0, 600)) for s in rnd.sample(stations, rnd.randint(1, 3))]
        goals = {s: rnd.randint(0, 600) for s in rnd.sample(stations, rnd.randint(1, 2))}
        options = router.Options(street_walks=rnd.random() < .8, goal_by_street_walk=rnd.random() < .7)
        return routes, walks, starts, goals, options

    def check(self, journey, walks, starts, goals, depart, case):
        parts = journey["parts"]
        self.assertEqual(parts[0][0], "start", case)
        where, t = parts[0][1], parts[0][3]
        self.assertGreaterEqual(t, depart + dict(starts)[where], case)
        for p in parts[1:]:
            if p[0] == "ride":
                _, r, trip, i, j = p
                self.assertEqual(r.stops[i], where, case)
                self.assertLess(i, j, case)
                self.assertGreaterEqual(r.starts[trip] + r.offsets[i], t, case)
                where, t = r.stops[j], r.starts[trip] + r.offsets[j]
            else:
                _, a, b, dep, arr, inside = p
                self.assertEqual(a, where, case)
                self.assertGreaterEqual(dep, t, case)
                self.assertIn(arr - dep, [m * MIN for other, m, _ in walks.get(a, ()) if other == b], case)
                where, t = b, arr
        self.assertIn(where, goals, case)
        self.assertEqual(journey["arrive"], t + goals[where], case)

    def test_random_networks(self):
        rnd = random.Random(95)
        found = 0
        for case in range(self.NETWORKS):
            routes, walks, starts, goals, options = self.network(rnd)
            journeys = router.raptor(routes, router.index_routes(routes), walks, starts, goals, 7 * 3600, options)
            for n, journey in enumerate(journeys):
                self.check(journey, walks, starts, goals, 7 * 3600, f"network {case}")
                if n:
                    self.assertLess(journey["arrive"], journeys[n - 1]["arrive"], f"network {case}")
                    self.assertGreater(journey["rides"], journeys[n - 1]["rides"], f"network {case}")
            found += bool(journeys)
        self.assertGreater(found, self.NETWORKS // 3)


class PaysTwiceTests(SimpleTestCase):
    """`router._pays_twice`, on journeys as rebuilt: what a trip that paid again has to beat by the toll, or not."""

    def parts(self, *rides_and_walks):
        a = router.Route("A", "N", ["a1", "a2"], [0, 60], [TEN])
        b = router.Route("B", "N", ["b1", "b2"], [0, 60], [TEN + 300])
        bus = router.Route("M", "N", ["m1", "m2"], [0, 60], [TEN + 200], mode="bus")
        bus2 = router.Route("Q", "N", ["q1", "q2"], [0, 60], [TEN + 500], mode="bus")
        boat = router.Route("SIF", "N", ["f1", "f2"], [0, 60], [TEN + 400], free=True)
        rail = router.Route("LIRR", "N", ["l1", "l2"], [0, 60], [TEN + 600], mode="lirr")
        named = {"A": a, "B": b, "M": bus, "Q": bus2, "SIF": boat, "LIRR": rail}
        out = [("start", "a1", 0, TEN)]
        for x in rides_and_walks:
            out.append(("ride", named[x], 0, 0, 1) if x in named else ("walk", "x", "y", 0, 60, x))
        return out

    def test_a_street_walk_between_two_subway_trains(self):
        self.assertTrue(router._pays_twice(self.parts("A", False, "B")))
        self.assertFalse(router._pays_twice(self.parts("A", True, "B")))  # a passage inside

    def test_a_free_out_of_system_transfer_is_one_fare(self):
        self.assertFalse(router._pays_twice(self.parts("A", False, "B"), lambda a, b: (a, b) == ("x", "y")))

    def test_a_street_walk_to_a_railroad_or_a_boat(self):
        self.assertFalse(router._pays_twice(self.parts("A", False, "LIRR")))
        self.assertFalse(router._pays_twice(self.parts("A", False, "SIF")))

    def test_two_changes_to_and_from_a_bus(self):
        self.assertFalse(router._pays_twice(self.parts("A", BUS, "M")))
        self.assertTrue(router._pays_twice(self.parts("A", BUS, "M", BUS, "B")))
        self.assertFalse(router._pays_twice(self.parts("M", BUS, "SIF", BUS, "Q")))  # S51 > SIF > M15: one change


class PaidOnlyArrivalTests(SimpleTestCase):
    """Codex on #321: where only the paid train gets to a station, the next round still scans the lines from there."""

    def search(self, extra_f=False):
        routes, _, walks = network(last_mode="subway", f_late=35, q_late=55)
        if not extra_f:
            routes[2].starts.pop()  # only the 10:11 F, which only the paid street walk catches
        routes[3].stops[0] = "q"  # the Q boards at "q" itself: a change in the station
        routes[3].starts[0] = TEN + 26 * MIN
        del walks["q"]
        return router.raptor(routes, router.index_routes(routes), walks, [("s", 0)], {"g": 0}, TEN,
                             router.Options(street_walks=True))

    def test_a_change_after_a_paid_only_arrival(self):
        quickest = self.search()[-1]
        self.assertEqual(rides(quickest), ["C", "F", "Q"])
        self.assertEqual(quickest["arrive"], TEN + 36 * MIN)

    def test_the_same_with_a_later_one_fare_train_there_too(self):
        quickest = self.search(extra_f=True)[-1]
        self.assertEqual(rides(quickest), ["C", "F", "Q"])
        self.assertEqual(quickest["arrive"], TEN + 36 * MIN)
