"""CL-57 (BUG-81): the Staten Island Ferry in the typical-times planner.

Right after a Render wake the subway timetable isn't loaded yet, so /api/trip/ answers with
`transit.plan_trip`. Its graph has only the subway's typical stopping patterns, so no trip crossed
between Staten Island and the rest of the city: St George -> Times Sq had no options at all.
"""
from datetime import date, datetime
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import ferry, planner, timetable, transit, typical_ferry

NY = timetable.NEW_YORK
ST_GEORGE = ferry.ST_GEORGE  # "501", the SIR station inside the ferry terminal
SOUTH_FERRY = ferry.WHITEHALL  # "330", the 1 at Whitehall Terminal
TOTTENVILLE = "522"
TIMES_SQ = "317"  # Times Sq-42 St (1, 2, 3)
WEEKDAY_RUSH = datetime(2026, 12, 30, 8, 0, tzinfo=NY)  # Wednesday: a boat every 15 minutes from St George
NIGHT = datetime(2026, 12, 30, 3, 0, tzinfo=NY)  # every 30 minutes
SATURDAY_MORNING = datetime(2027, 1, 2, 8, 0, tzinfo=NY)  # weekends have no rush service
FERRY_ROUTE = ferry.ROUTE


def _rides(option):
    return [leg for leg in option["legs"] if leg["kind"] == "ride"]


def _ferry_legs(option):
    return [leg for leg in _rides(option) if leg["route"] == FERRY_ROUTE]


class TypicalFerryPlanTripTests(SimpleTestCase):
    def test_st_george_to_times_sq_crosses_on_the_ferry(self):
        without = transit.plan_trip(TIMES_SQ, start=ST_GEORGE, ferry=False)
        self.assertEqual(without["options"], [])  # the bug: no way off Staten Island
        result = transit.plan_trip(TIMES_SQ, start=ST_GEORGE, when=WEEKDAY_RUSH)
        self.assertTrue(result["options"])
        for option in result["options"]:
            self.assertEqual(len(_ferry_legs(option)), 1)
        first = result["options"][0]
        boat = _ferry_legs(first)[0]
        self.assertEqual((boat["from"]["id"], boat["to"]["id"]), (ST_GEORGE, SOUTH_FERRY))
        self.assertEqual(boat["mode"], "ferry")
        self.assertEqual(boat["minutes"], ferry.CROSSING_SECONDS / 60)
        self.assertTrue(boat["typical"] and boat["free"] and boat["estimated"])
        self.assertEqual(boat["toward"], ["Whitehall Terminal (Manhattan)"])
        self.assertLess(first["minutes"], 90)  # 7.5 min wait + 25 min crossing + the 1 to Times Sq
        self.assertEqual(first["fare"]["total"], 3.0)  # the ferry is free; one subway fare
        self.assertEqual(boat["fare_paid"], 0.0)

    def test_the_wait_for_a_boat_counts_from_the_start(self):
        # Starting at St George itself, there's no walk before the boat: its wait must still count.
        option = transit.plan_trip(SOUTH_FERRY, start=ST_GEORGE, when=WEEKDAY_RUSH)["options"][0]
        wait, boat = option["legs"][:2]
        self.assertEqual(wait["kind"], "transfer")
        self.assertEqual(wait["at"]["id"], ST_GEORGE)
        self.assertEqual(wait["how"], transit.FERRY_LANDING)  # "Wait at the St George ferry landing" (Codex, #163)
        self.assertEqual(wait["minutes"], 7.5)  # half of the 15-minute rush-hour gap
        self.assertEqual(boat["every_min"], 15)
        self.assertEqual(option["minutes"], round(7.5 + ferry.CROSSING_SECONDS / 60))

    def test_the_wait_follows_the_published_pattern(self):
        rush = transit.plan_trip(SOUTH_FERRY, start=ST_GEORGE, when=WEEKDAY_RUSH)["options"][0]
        night = transit.plan_trip(SOUTH_FERRY, start=ST_GEORGE, when=NIGHT)["options"][0]
        weekend = transit.plan_trip(SOUTH_FERRY, start=ST_GEORGE, when=SATURDAY_MORNING)["options"][0]
        self.assertEqual(_ferry_legs(rush)[0]["every_min"], 15)
        self.assertEqual(_ferry_legs(night)[0]["every_min"], 30)
        self.assertEqual(_ferry_legs(weekend)[0]["every_min"], 30)
        self.assertEqual(night["legs"][0]["minutes"], 15.0)

    def test_both_ways_and_from_the_far_end_of_the_island(self):
        back = transit.plan_trip(ST_GEORGE, start=TIMES_SQ, when=WEEKDAY_RUSH)["options"]
        self.assertTrue(back)
        boat = _ferry_legs(back[0])[0]
        self.assertEqual((boat["from"]["id"], boat["to"]["id"]), (SOUTH_FERRY, ST_GEORGE))
        self.assertEqual(boat["toward"], ["St. George Terminal (Staten Island)"])
        far = transit.plan_trip(TIMES_SQ, start=TOTTENVILLE, when=WEEKDAY_RUSH)["options"]
        self.assertTrue(far)
        self.assertEqual([leg["route"] for leg in _rides(far[0])][:2], ["SI", FERRY_ROUTE])

    def test_the_wait_before_a_boat_is_at_the_landing_and_after_it_is_for_the_next_ride(self):
        def waits(option):
            legs = option["legs"]
            return [(leg["at"]["id"], leg["how"], legs[i + 1]["route"]) for i, leg in enumerate(legs[:-1])
                    if leg["kind"] == "transfer" and legs[i + 1]["kind"] == "ride"]

        for start, goal in ((TOTTENVILLE, TIMES_SQ), (TIMES_SQ, TOTTENVILLE), (TIMES_SQ, ST_GEORGE)):
            with self.subTest(f"{start} -> {goal}"):
                found = waits(transit.plan_trip(goal, start=start, when=WEEKDAY_RUSH)["options"][0])
                self.assertTrue(any(route == FERRY_ROUTE for _, _, route in found))
                for at, how, route in found:
                    if route == FERRY_ROUTE:
                        self.assertEqual(how, transit.FERRY_LANDING)
                    else:  # off the boat and onto the SIR or the subway: platform wording, never the landing
                        self.assertNotEqual(how, transit.FERRY_LANDING, (at, route))

    def test_not_used_off_staten_island_or_when_left_out(self):
        result = transit.plan_trip(TIMES_SQ, start="127", when=WEEKDAY_RUSH)  # DeKalb Av, Brooklyn
        self.assertTrue(result["options"])
        self.assertFalse(any(_ferry_legs(o) for o in result["options"]))
        self.assertEqual(transit.plan_trip(TIMES_SQ, start=ST_GEORGE, exclude=[FERRY_ROUTE])["options"], [])

    def test_step_free_trip_crosses_too(self):
        result = transit.plan_trip(TIMES_SQ, start=ST_GEORGE, step_free=True, when=WEEKDAY_RUSH)
        self.assertTrue(result["options"])
        self.assertTrue(_ferry_legs(result["options"][0]))


class TypicalFerryNetworkTests(SimpleTestCase):
    def test_usual_gap_is_the_published_gap_around_the_time(self):
        wednesday = date(2026, 12, 30)
        net = typical_ferry.network(wednesday, 8 * 3600)
        self.assertEqual(net["waits"], {"to_manhattan": 7.5, "to_staten_island": 7.5})
        self.assertEqual(net["hops"][(FERRY_ROUTE, "to_manhattan", ST_GEORGE)], [(SOUTH_FERRY, 25.0)])
        # Just before midnight, the next boat is the 00:00 one: no gap across the end of the day
        self.assertEqual(typical_ferry.network(wednesday, 23 * 3600 + 50 * 60)["waits"]["to_manhattan"], 15.0)
        # After midnight on the service day (seconds past 24 h): the next morning's pattern
        self.assertEqual(typical_ferry.network(wednesday, 24 * 3600 + 3600)["waits"]["to_manhattan"], 15.0)


class TypicalFerryApiTests(SimpleTestCase):
    def test_api_answers_with_the_ferry_before_the_timetable_loads(self):
        params = {"from": ST_GEORGE, "to": TIMES_SQ, "depart": str(int(WEEKDAY_RUSH.timestamp()))}
        with patch.object(planner, "plan_timed", return_value=None):  # the timetable isn't loaded yet
            data = self.client.get("/api/trip/", params).json()
            avoided = self.client.get("/api/trip/", {**params, "avoid": "ferry"}).json()
        self.assertEqual(data["basis"], "typical")
        self.assertTrue(data["options"])
        boat = _ferry_legs(data["options"][0])[0]
        self.assertEqual(boat["route_name"], "Staten Island Ferry")
        self.assertEqual(boat["every_min"], 15)
        self.assertEqual(avoided["options"], [])  # avoid=ferry leaves it out, as the timed planner does


class TimedFerryWaitWordingTests(SimpleTestCase):
    """The timed planner said "Go to the other platform" before the Staten Island Ferry too: its `how` for a
    wait at a landing knew only NYC Ferry (Codex's review of #163). Planned on the 2017 subway fixture."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        from myapp.test_routing_matrix import RoutingMatrixTests
        cls.matrix = RoutingMatrixTests
        cls.matrix.setUpClass()

    @classmethod
    def tearDownClass(cls):
        cls.matrix.tearDownClass()
        cls.matrix.doClassCleanups()  # its database guard is a class cleanup, which tearDownClass doesn't run
        super().tearDownClass()

    def test_wait_before_the_boat_is_at_the_landing(self):
        from myapp.test_routing_matrix import SAT
        planner_case = self.matrix("test_every_case_gets_a_rideable_sensible_answer")
        _, result = planner_case.plan("tottenville", "coney_island", SAT, 11, 0)
        crossings = 0
        for option in result["options"]:
            legs = option["legs"]
            for i, leg in enumerate(legs[:-1]):
                nxt = legs[i + 1]
                if leg["kind"] == "transfer" and nxt["kind"] == "ride":
                    if nxt["route"] == FERRY_ROUTE:
                        crossings += 1
                        self.assertEqual(leg["how"], transit.FERRY_LANDING)
                    else:
                        self.assertNotEqual(leg["how"], transit.FERRY_LANDING)
        self.assertTrue(crossings)
