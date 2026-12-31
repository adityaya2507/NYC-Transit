"""CL-75 / BUG-99: a street walk to the Staten Island Ferry isn't charged as a second fare.

`router.raptor` adds STREET_WALK_TOLL_SECONDS to every street walk between rides, because walking out of the system
means paying again. Boarding the ferry costs nothing, so the toll made the search miss boats: Bronx Park East ->
Stapleton (Wed 13:00, 2017 timetable) was shown at 15:06 via the W and the 14:30 boat, not 14:41 via the 5 to Bowling
Green and the 14:00 boat. Whitehall's stop also serves the 1, where a walk in does mean paying again, so only free
routes board from the untolled walk."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import ferry, planner, router, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
TEN = 10 * 3600
MIN = 60

# A synthetic network. From "a", line X reaches "b" (a street walk from the terminal "w") and line Z reaches "p"
# (a passage inside to "w"). At "w" a free boat and a paid line Y both board.
WALK_B_TO_W_MIN = 5
PASSAGE_P_TO_W_MIN = 2


def network(free=True):
    routes = [
        router.Route("X", "N", ["a", "b"], [0, 5 * MIN], [TEN]),  # at b 10:05, at w on foot 10:10
        router.Route("Z", "N", ["a", "p"], [0, 13 * MIN], [TEN]),  # at p 10:13, at w inside 10:15
        router.Route("BOAT", "S", ["w", "s"], [0, 25 * MIN], [TEN + 12 * MIN, TEN + 42 * MIN], free=free),
        router.Route("Y", "N", ["w", "y"], [0, 10 * MIN], [TEN + 12 * MIN, TEN + 17 * MIN]),
    ]
    walks = {"b": [("w", WALK_B_TO_W_MIN, False)], "p": [("w", PASSAGE_P_TO_W_MIN, True)]}
    return routes, router.index_routes(routes), walks


def search(goal, free=True, street_walks=True):
    routes, serving, walks = network(free)
    return router.raptor(routes, serving, walks, [("a", 0)], {goal: 0}, TEN, router.Options(street_walks=street_walks))


def rides(journey):
    return [p[1].route for p in journey["parts"] if p[0] == "ride"]


class RouterTollTests(SimpleTestCase):
    def test_a_walk_to_a_free_boat_catches_the_earlier_boat(self):
        found = search("s")
        self.assertEqual(rides(found[-1]), ["X", "BOAT"])
        self.assertEqual(found[-1]["arrive"], TEN + 12 * MIN + 25 * MIN)

    def test_the_same_boat_charging_a_fare_still_pays_the_toll(self):
        # Not free: the passage (10:15) beats the tolled walk (10:30) to "w", and a one-fare search takes the 10:42 boat
        found = search("s", free=False, street_walks=False)
        self.assertEqual(rides(found[-1]), ["Z", "BOAT"])
        self.assertEqual(found[-1]["arrive"], TEN + 42 * MIN + 25 * MIN)
        # The walk is a second fare, kept as paid again (CL-95): the usual search takes the 10:12 boat only because it
        # gets there 30 minutes sooner, more than STREET_WALK_TOLL_SECONDS (the paid line Y below saves 5: no)
        found = search("s", free=False)
        self.assertEqual(rides(found[-1]), ["X", "BOAT"])
        self.assertEqual(found[-1]["arrive"], TEN + 12 * MIN + 25 * MIN)

    def test_a_walk_to_a_paid_line_at_the_same_stop_still_pays_the_toll(self):
        # Y at 10:12 is reachable only by the street walk, which costs a second fare: take Y at 10:17 via the passage
        found = search("y")
        self.assertEqual(rides(found[-1]), ["Z", "Y"])
        self.assertEqual(found[-1]["arrive"], TEN + 17 * MIN + 10 * MIN)

    def test_the_journey_rebuilds_with_the_walk_it_boarded_from(self):
        parts = search("s")[-1]["parts"]
        walk = next(p for p in parts if p[0] == "walk")
        self.assertEqual((walk[1], walk[2], walk[5]), ("b", "w", False))
        self.assertEqual(walk[4] - walk[3], WALK_B_TO_W_MIN * MIN)

    def test_a_one_fare_search_may_walk_to_a_free_boat(self):
        # street_walks=False keeps a trip to one fare; walking to a boat that costs nothing doesn't break that
        found = search("s", street_walks=False)
        self.assertEqual(rides(found[-1]), ["X", "BOAT"])
        self.assertEqual(found[-1]["arrive"], TEN + 12 * MIN + 25 * MIN)

    def test_a_one_fare_search_still_never_walks_to_a_paid_line(self):
        found = search("y", street_walks=False)
        self.assertEqual(rides(found[-1]), ["Z", "Y"])
        self.assertFalse(any(p[0] == "walk" and not p[5] for j in found for p in j["parts"]))
        self.assertEqual(rides(search("s", free=False, street_walks=False)[-1]), ["Z", "BOAT"])

    def test_the_staten_island_ferry_is_free(self):
        self.assertTrue(all(r.free for r in ferry.routes(datetime(2017, 7, 12).date())))


# Codex's fixture on #292: a paid train that gets to the boat's stop first, but is ready to board later than the
# walk, once its change time is added. Start at "a" 10:19:30; X reaches "b" 10:24:30, a 5-minute street walk to the
# terminal "330" is ready 10:29:30. The free boat leaves 10:30 and 11:00 (25 min). A paid "1" from "a" gets to "330"
# at `one_arrives`, then needs CHANGE_AT_WHITEHALL_SECONDS before boarding.
CHANGE_AT_WHITEHALL_SECONDS = 180
START = TEN + 19 * MIN + 30
FIRST_BOAT, SECOND_BOAT = TEN + 30 * MIN, TEN + 60 * MIN
CROSSING = 25 * MIN


def whitehall(one_arrives, street_walks):
    routes = [
        router.Route("X", "N", ["a", "b"], [0, 5 * MIN], [START]),
        router.Route("1", "S", ["a", "330"], [0, one_arrives - START], [START]),
        router.Route("SIF", "S", ["330", "501"], [0, CROSSING], [FIRST_BOAT, SECOND_BOAT], free=True),
    ]
    walks = {"b": [("330", WALK_B_TO_W_MIN, False)]}
    options = router.Options(street_walks=street_walks, change=lambda sid, same: CHANGE_AT_WHITEHALL_SECONDS)
    return router.raptor(routes, router.index_routes(routes), walks, [("a", 0)], {"501": 0}, START, options)


class ArrivesFirstReadyLaterTests(SimpleTestCase):
    def assert_first_boat(self, one_arrives):
        for street_walks in (True, False):
            with self.subTest(street_walks=street_walks):
                best = whitehall(one_arrives, street_walks)[-1]
                self.assertEqual(best["arrive"], FIRST_BOAT + CROSSING)
                self.assertEqual(rides(best), ["X", "SIF"])

    def test_a_train_in_first_but_ready_later_doesnt_cost_the_boat(self):
        self.assert_first_boat(TEN + 29 * MIN)  # in 10:29:00, ready 10:32:00: was the 11:00 boat

    def test_a_train_in_at_the_same_moment_doesnt_cost_the_boat(self):
        self.assert_first_boat(TEN + 29 * MIN + 30)

    def test_a_train_in_after_the_walk_doesnt_cost_the_boat(self):
        self.assert_first_boat(TEN + 30 * MIN + 30)

    def test_a_train_ready_first_still_boards(self):
        # in 10:25:00, ready 10:28:00, before the walk: the 1 takes the 10:30 boat, with no walk
        best = whitehall(TEN + 25 * MIN, True)[-1]
        self.assertEqual(best["arrive"], FIRST_BOAT + CROSSING)
        self.assertEqual(rides(best), ["1", "SIF"])


class SameSailingTests(SimpleTestCase):
    """Codex on #292 (case 1058): when the ordinary label and the untolled walk catch the same boat, the ordinary one
    boards. Its time carries the toll of any street walk earlier in the trip; the walk's doesn't, so preferring the walk
    would swap a one-fare trip for one that walked out of the subway before Bowling Green and pays twice."""

    def search(self, boat_starts):
        routes = [
            router.Route("P", "N", ["a", "c"], [0, 5 * MIN], [TEN]),  # one fare: P, a passage, then Q into the terminal
            router.Route("Q", "N", ["d", "w"], [0, 16 * MIN], [TEN + 8 * MIN]),  # at w 10:24, ready 10:26
            router.Route("R", "N", ["a", "e"], [0, 3 * MIN], [TEN]),  # two fares: R, a street walk, then S
            router.Route("S", "N", ["f", "g"], [0, 9 * MIN], [TEN + 6 * MIN]),  # at g 10:15, on foot to w 10:20
            router.Route("BOAT", "S", ["w", "s"], [0, 25 * MIN], boat_starts, free=True),
        ]
        walks = {"c": [("d", 1, True)], "e": [("f", 2, False)], "g": [("w", WALK_B_TO_W_MIN, False)]}
        return router.raptor(routes, router.index_routes(routes), walks, [("a", 0)], {"s": 0}, TEN)

    def test_on_the_same_boat_the_one_fare_way_boards(self):
        found = self.search([TEN + 30 * MIN, TEN + 60 * MIN])
        self.assertEqual(found[-1]["arrive"], TEN + 55 * MIN)
        self.assertEqual(rides(found[-1]), ["P", "Q", "BOAT"])

    def test_the_walk_still_boards_an_earlier_boat(self):
        found = self.search([TEN + 22 * MIN, TEN + 52 * MIN])  # 10:22: only the walk (ready 10:20) makes it
        self.assertEqual(found[-1]["arrive"], TEN + 47 * MIN)
        self.assertEqual(rides(found[-1]), ["R", "S", "BOAT"])


class StatenIslandTripTests(SimpleTestCase):
    """The rider's view, on the 2017 test timetable (buses left out, as in CL-72)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, start, goal, moment):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(start=start, goal=goal, depart=moment, live=False, table=self.table,
                                      avoid=("bus",)) or {"options": []}

    def first(self, answer):
        option = min(answer["options"], key=lambda o: o["arrive_at"])
        return option, [leg for leg in option["legs"] if leg["kind"] == "ride"]

    def assert_by_bowling_green(self, start, goal, moment, arrive):
        option, legs = self.first(self.plan(start, goal, moment))
        self.assertEqual(datetime.fromtimestamp(option["arrive_at"], timetable.NEW_YORK).strftime("%H:%M"), arrive)
        boat = [n for n, leg in enumerate(legs) if leg["route"] == ferry.ROUTE]
        self.assertEqual(len(boat), 1)
        self.assertEqual(legs[boat[0] - 1]["to"]["name"], "Bowling Green")
        self.assertEqual(option["fare"]["total"], 3.0)

    def test_bronx_park_east_to_stapleton(self):
        # was 15:06 via the 2 and the W to Whitehall St and the 14:30 boat
        self.assert_by_bowling_green("425", "503", datetime(2017, 7, 12, 13, 0, tzinfo=timetable.NEW_YORK), "14:41")

    def test_parsons_blvd_to_jefferson_av(self):
        # was 15:17 via the F and the R
        self.assert_by_bowling_green("256", "508", datetime(2017, 7, 12, 13, 0, tzinfo=timetable.NEW_YORK), "14:52")

    def test_21_st_queensbridge_to_huguenot_on_saturday(self):
        # was 20:07 via the F and the R
        self.assert_by_bowling_green("221", "516", datetime(2017, 7, 15, 17, 45, tzinfo=timetable.NEW_YORK), "19:37")

    def test_whitlock_av_to_staten_island_keeps_the_one_fare_trip(self):
        # Codex on #292, matrix case 1058: Sat 21:39, the 6 and 4 suspended. Both ways make the 23:00 boat; before the
        # fix the only option walked the street at 138 St to the 4 ($6) instead of the 6 and the R ($3).
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            answer = planner.plan_timed(start="370", goal="513", depart=datetime(2017, 7, 15, 21, 39, tzinfo=timetable.NEW_YORK),
                                        problems={"6": "Suspended", "4": "Suspended", "1": "Delays"}, live=False)
        option = min(answer["options"], key=lambda o: o["arrive_at"])
        self.assertEqual(option["fare"]["total"], 3.0)
        self.assertIn("R", option["routes"])

    def test_back_from_staten_island_is_unchanged(self):
        # The toll on the walk from the boat to Bowling Green didn't cost a boat: the first arrival stays 14:55.
        option, legs = self.first(self.plan("503", "425", datetime(2017, 7, 12, 13, 0, tzinfo=timetable.NEW_YORK)))
        self.assertEqual(datetime.fromtimestamp(option["arrive_at"], timetable.NEW_YORK).strftime("%H:%M"), "14:55")
        self.assertEqual(legs[1]["route"], ferry.ROUTE)
