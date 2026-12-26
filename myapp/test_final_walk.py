"""CL-59 (BUG-83): the walk at the end of a trip starts where the last ride leaves you, and counts all of it.

With the bus schedule loaded, RAPTOR could end a trip with a street walk from the last station to a bus stop
near the place, then the final walk from that stop. planner._legs showed only the second part, so the trip
"walked" from Rockaway Blvd/90 St, not from 88 St, the walk was minutes short of the arrival time, walk_m
and the exit stairs were missing it, and the walking limit counted only the last part. Now a goal counts
only when a ride (or a passage inside the station after one) reaches it on a trip to a place; the
station is a goal itself. A trip to a station can still end with a walk along the street to it.
_legs also shows any passage before the final walk as part of it. Planned on the bundled 2017 subway
timetable and the bundled bus schedule, like test_bus_to_subway_change."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, journey_checks, planner, router, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
BUS_LOAD_SECONDS = 120
# Two of the journey matrix's address trips that end this way (12 Jul 2017, a Wednesday).
UPPER_EAST_SIDE = (40.7761, -73.95152)
WOODHAVEN = (40.68313, -73.84898)  # near 88 St (A) and the Rockaway Blvd/90 St bus stop
GLENDALE = (40.69179, -73.85085)
HARLEM = (40.8019, -73.94832)  # near 116 St, and the E 116 St/Madison Av bus stop
TRIPS = [(UPPER_EAST_SIDE, WOODHAVEN, 8, 1), (GLENDALE, HARLEM, 15, 4)]


class FinalWalkTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        if buses.current(wait_seconds=BUS_LOAD_SECONDS) is None:
            raise AssertionError("the bundled bus schedule didn't load")

    def plan(self, start, goal, hour, minute):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(location=start, goal_point=goal, live=False, table=self.table,
                                      depart=datetime(2017, 7, 12, hour, minute, tzinfo=NY))["options"]

    def test_the_last_walk_starts_at_the_station_the_last_ride_reaches(self):
        for start, goal, hour, minute in TRIPS:
            for option in self.plan(start, goal, hour, minute):
                rides = [leg for leg in option["legs"] if leg["kind"] == "ride"]
                walk = option["legs"][-1]
                with self.subTest(goal=goal, labels=option["labels"]):
                    self.assertEqual(walk["kind"], "walk")
                    self.assertTrue(journey_checks._joins(rides[-1]["to"], walk["from"]), (rides[-1]["to"], walk["from"]))
                    # From a subway station: its exit, so navigation sends you up the right stairs.
                    if rides[-1].get("mode") in (None, "subway"):
                        self.assertIn("exit", walk)

    def test_the_arrival_is_the_last_ride_plus_the_walk(self):
        for start, goal, hour, minute in TRIPS:
            for option in self.plan(start, goal, hour, minute):
                with self.subTest(goal=goal, labels=option["labels"]):
                    rides = [leg for leg in option["legs"] if leg["kind"] == "ride"]
                    self.assertEqual(journey_checks._timeline_problems(option, rides), set())

    def test_the_88_st_trips_walk_from_88_st(self):
        # Before: 1.7 min "from" the Rockaway Blvd/90 St bus stop, arriving 5.4 min after the A, walk_m 595.
        options = self.plan(UPPER_EAST_SIDE, WOODHAVEN, 8, 1)
        ends = [o for o in options if o["legs"][-1]["from"].get("name") == "88 St"]
        self.assertTrue(ends)
        self.assertFalse([o for o in options if o["legs"][-1]["from"].get("bus_stop")])
        for option in ends:
            arrive = [leg for leg in option["legs"] if leg["kind"] == "ride"][-1]["arrive"]
            self.assertAlmostEqual(option["legs"][-1]["minutes"] * 60, option["arrive_at"] - arrive, delta=journey_checks.TIMELINE_SLACK_SECONDS)


class GoalReachedOnFootTests(SimpleTestCase):
    """router.raptor: a goal reached by a street walk from a station doesn't end the trip; the station does."""

    def plan(self, goals, inside, to_a_place=True):
        line = router.Route("X", "N", ["S", "T"], [0, 600], [8 * 3600])
        routes = [line]
        walks = {"T": [("STOP", 3, inside)], "STOP": [("T", 3, inside)]}
        options = router.Options(goal_by_street_walk=not to_a_place)
        journeys = router.raptor(routes, router.index_routes(routes), walks, [("S", 0)], goals, 8 * 3600 - 60, options)
        return min(journeys, key=lambda j: j["arrive"]) if journeys else None

    def test_a_bus_stop_reached_on_foot_is_not_the_end(self):
        self.assertIsNone(self.plan({"STOP": 60}, "bus"))  # only the stop is a goal: no trip ends there on foot
        journey = self.plan({"STOP": 60, "T": 300}, "bus")  # the station is a goal too: it ends there
        self.assertEqual(journey["goal"], "T")
        self.assertEqual(journey["arrive"], 8 * 3600 + 600 + 300)

    def test_a_street_walk_between_stations_is_not_the_end_either(self):
        self.assertIsNone(self.plan({"STOP": 60}, False))

    def test_a_quicker_walk_to_the_stop_doesnt_erase_the_ride_to_it(self):
        # Codex on #169: Y rides to STOP (08:15); X to T and a 3-minute walk gets there 08:13. The ride still ends it.
        x = router.Route("X", "N", ["S", "T"], [0, 600], [28800])
        y = router.Route("Y", "N", ["S", "STOP"], [0, 900], [28800])
        routes = [x, y]
        options = router.Options(goal_by_street_walk=False)
        for walks in ({}, {"T": [("STOP", 3, "bus")]}):
            with self.subTest(walks=walks):
                journeys = router.raptor(routes, router.index_routes(routes), walks, [("S", 0)], {"STOP": 60}, 28740, options)
                journey = min(journeys, key=lambda j: j["arrive"])
                self.assertEqual(journey["arrive"], 29760)
                self.assertEqual([p[1].route for p in journey["parts"] if p[0] == "ride"], ["Y"])

    def test_the_ride_to_the_stop_can_come_in_a_later_round(self):
        # Round 1 walks to STOP at 08:13 (not a goal arrival); round 2 rides Y then Z there at 08:20.
        x = router.Route("X", "N", ["S", "T"], [0, 600], [28800])
        y = router.Route("Y", "N", ["S", "U"], [0, 300], [28800])
        z = router.Route("Z", "N", ["U", "STOP"], [0, 600], [29400])
        routes = [x, y, z]
        options = router.Options(goal_by_street_walk=False)
        journeys = router.raptor(routes, router.index_routes(routes), {"T": [("STOP", 3, "bus")]}, [("S", 0)],
                                 {"STOP": 60}, 28740, options)
        journey = min(journeys, key=lambda j: j["arrive"])
        self.assertEqual(journey["arrive"], 30000 + 60)
        self.assertEqual([p[1].route for p in journey["parts"] if p[0] == "ride"], ["Y", "Z"])

    def test_to_a_station_a_street_walk_still_ends_the_trip(self):
        journey = self.plan({"STOP": 0}, False, to_a_place=False)
        self.assertEqual(journey["goal"], "STOP")

    def test_a_passage_inside_the_station_still_is(self):
        journey = self.plan({"STOP": 60}, True)
        self.assertEqual(journey["goal"], "STOP")
        self.assertEqual([p[0] for p in journey["parts"]][-1], "walk")

    def test_after_a_ride_kept_only_as_a_goal_a_passage_inside_still_counts(self):
        # Round 1: the X to T and a walk to the bus stop A (08:13), which is in `best` first. Round 2: the Z from
        # T reaches A at 08:20, kept only as a goal arrival; the passage inside to the goal platform B (2 min)
        # from it is still the end of the trip.
        x = router.Route("X", "N", ["S", "T"], [0, 600], [8 * 3600])
        z = router.Route("Z", "N", ["T", "A"], [0, 300], [8 * 3600 + 900])
        routes = [x, z]
        walks = {"T": [("A", 3, "bus")], "A": [("B", 2, True)]}
        options = router.Options(goal_by_street_walk=False)
        journeys = router.raptor(routes, router.index_routes(routes), walks, [("S", 0)], {"B": 60}, 8 * 3600 - 60, options)
        self.assertEqual([j["arrive"] for j in journeys], [8 * 3600 + 1200 + 120 + 60])
        self.assertEqual(journeys[0]["parts"][-1][:3], ("walk", "A", "B"))

class TimelineCheckTests(SimpleTestCase):
    """journey_checks._timeline_problems on hand-made trips, so it's known to catch each kind of slip."""

    def trip(self, final_from=None, final_minutes=5, arrive_at=None, walk_between=2):
        first = {"kind": "ride", "route": "A", "from": {"id": "A1"}, "to": {"id": "B1"}, "depart": 1000, "arrive": 1600,
                 "stops": [{"id": "A1", "time": 1000}, {"id": "B1", "time": 1600}]}
        second = {"kind": "ride", "route": "C", "from": {"id": "B1"}, "to": {"id": "C1"}, "depart": 1900, "arrive": 2500,
                  "stops": [{"id": "B1", "time": 1900}, {"id": "C1", "time": 2500}]}
        legs = [first, {"kind": "walk", "from": {"id": "B1"}, "to": {"id": "B1"}, "minutes": walk_between}, second,
                {"kind": "walk", "from": final_from or {"id": "C1"}, "to": {"id": None, "name": "Home"}, "minutes": final_minutes, "final": True}]
        option = {"legs": legs, "arrive_at": arrive_at if arrive_at is not None else 2500 + final_minutes * 60}
        return option, [first, second]

    def test_a_trip_that_adds_up_is_fine(self):
        self.assertEqual(journey_checks._timeline_problems(*self.trip()), set())

    def test_each_slip_is_caught(self):
        self.assertIn("legs don't join", journey_checks._timeline_problems(*self.trip(final_from={"id": None, "name": "A bus stop"})))
        self.assertIn("the arrival doesn't follow from the last ride and walk", journey_checks._timeline_problems(*self.trip(arrive_at=2500 + 9 * 60)))
        self.assertIn("a walk between rides takes longer than the time for it", journey_checks._timeline_problems(*self.trip(walk_between=8)))
        option, rides = self.trip()
        rides[0]["stops"][-1]["time"] = 1700
        self.assertIn("a ride's times don't match its stops", journey_checks._timeline_problems(option, rides))
