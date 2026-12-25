"""CL-37: "leave later" (BUG-61, router._leave_late) keeps a little spare time on the connection it moves.

Line X runs every minute from S to T (10 min); line Y leaves T once, at 08:00, for G. RAPTOR takes the
first X and waits at T; _leave_late moves that X later, but no later than LEAVE_LATE_SPARE_SECONDS more
than the change itself, so a train a minute late still makes the 08:00."""
from django.test import SimpleTestCase

from myapp import router

H = 3600
CHANGE = 180  # the change time at T used in these tests
Y_DEPARTS = 8 * H


def _network(walk_to=None):
    x = router.Route("X", "N", ["S", "T"], [0, 600], [7 * H + 60 * m for m in range(121)])
    y_from = walk_to or "T"
    y = router.Route("Y", "N", [y_from, "G"], [0, 600], [Y_DEPARTS])
    routes = [x, y]
    walks = {"T": [(walk_to, 2, True)], walk_to: [("T", 2, True)]} if walk_to else {}
    return routes, router.index_routes(routes), walks


def _plan(depart, walk_to=None):
    routes, serving, walks = _network(walk_to)
    options = router.Options(change=lambda sid, same: CHANGE)
    journeys = router.raptor(routes, serving, walks, [("S", 0)], {"G": 0}, depart, options)
    journey = min(journeys, key=lambda j: j["arrive"])
    rides = [p for p in journey["parts"] if p[0] == "ride"]
    (_, x, trip, i, j), (_, y, trip2, i2, _) = rides
    return journey, x.starts[trip] + x.offsets[i], x.starts[trip] + x.offsets[j], y.starts[trip2] + y.offsets[i2]


class LeaveLateSpareTime(SimpleTestCase):
    def test_a_moved_train_keeps_spare_time_at_the_change(self):
        journey, x_departs, x_arrives, y_departs = _plan(7 * H)
        self.assertEqual(journey["arrive"], Y_DEPARTS + 600)  # the arrival never changes
        self.assertEqual(y_departs - x_arrives, CHANGE + router.LEAVE_LATE_SPARE_SECONDS)
        self.assertGreater(x_departs, 7 * H + 30 * 60)  # still no long wait on the platform (BUG-61)

    def test_never_moved_earlier_than_the_first_train_that_makes_it(self):
        # Leaving at 07:46 the first X gets to T at 07:56: 4 min, less than change + spare. It stays.
        _, x_departs, _, _ = _plan(7 * H + 46 * 60)
        self.assertEqual(x_departs, 7 * H + 46 * 60)

    def test_spare_time_after_a_walk_between_stations_too(self):
        journey, _, x_arrives, y_departs = _plan(7 * H, walk_to="T2")
        self.assertEqual(journey["arrive"], Y_DEPARTS + 600)
        self.assertEqual(y_departs - x_arrives, 2 * 60 + router.LEAVE_LATE_SPARE_SECONDS)
