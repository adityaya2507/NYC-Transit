"""A2-19 (Gemini's C12/C14 on #3): a walk to or from a stop never goes straight across open water.

Jersey City -> WTC used to walk 42 minutes across the Hudson to Rector St (or 29 to a Battery Park City bus), and
Governors Island -> Times Sq 22 minutes across the harbour to South Ferry, on main and in production alike.
"""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, landmass, planner, timetable, transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
WEDNESDAY_10AM = datetime(2017, 7, 12, 10, 0, tzinfo=timetable.NEW_YORK)

JERSEY_CITY = (40.7178, -74.0431)
HOBOKEN = (40.7440, -74.0320)
FORT_LEE = (40.8510, -73.9660)
GOVERNORS_ISLAND = (40.6895, -74.0168)
LIBERTY_ISLAND = (40.6892, -74.0445)
WTC = (40.7127, -74.0119)
CITY_ISLAND = (40.8468, -73.7868)
YONKERS = (40.9050, -73.8960)
ELMONT = (40.7009, -73.7129)
HUNTERS_POINT = (40.7425, -73.9580)
ROOSEVELT_ISLAND = (40.7616, -73.9493)
CHELSEA_PIERS = (40.7465, -74.0105)


def starts(point):
    stations = tr._stations()
    return [stations[sid] for sid, _ in tr._start_points(None, point)]


class ReachTests(SimpleTestCase):
    def test_open_water_is_not_a_walk(self):
        for a, b in ((JERSEY_CITY, WTC), (HOBOKEN, WTC), (GOVERNORS_ISLAND, WTC), (LIBERTY_ISLAND, WTC)):
            self.assertIsNone(landmass.reach(a, b), (a, b))
            self.assertIsNone(landmass.reach(b, a), (b, a))

    def test_the_city_edge_on_land_is_a_walk(self):
        self.assertEqual(landmass.reach(YONKERS, (40.8890, -73.8990)), landmass.SAME)  # to the Bronx
        self.assertEqual(landmass.reach(ELMONT, (40.7180, -73.7350)), landmass.SAME)  # to Queens

    def test_a_footpath_bridge_is_a_walk_of_its_own_kind(self):
        self.assertEqual(landmass.reach(CITY_ISLAND, (40.8526, -73.8282)), landmass.BRIDGED)  # Pelham Bay Park
        self.assertEqual(landmass.reach(FORT_LEE, (40.8472, -73.9398)), landmass.BRIDGED)  # the GWB footpath
        self.assertIsNone(landmass.reach(JERSEY_CITY, (40.8472, -73.9398)))  # south of the GWB: no bridge to walk

    def test_a_pier_is_its_shore(self):
        self.assertEqual(landmass.reach(CHELSEA_PIERS, (40.7466, -73.9970)), landmass.SAME)


class StartPointTests(SimpleTestCase):
    def test_no_station_across_the_hudson_or_the_harbour(self):
        for place in (JERSEY_CITY, HOBOKEN, GOVERNORS_ISLAND, LIBERTY_ISLAND):
            self.assertEqual(starts(place), [], place)

    def test_same_land_comes_first(self):
        # Long Island City: Manhattan is "close" only as the crow flies, so only Queens stations
        self.assertTrue(starts(HUNTERS_POINT))
        self.assertTrue(all(landmass.reach(HUNTERS_POINT, (s["lat"], s["lon"])) == landmass.SAME for s in starts(HUNTERS_POINT)))
        self.assertEqual([s["name"] for s in starts(ROOSEVELT_ISLAND)], ["Roosevelt Island"])

    def test_a_bridge_when_the_land_has_no_station(self):
        self.assertIn("Pelham Bay Park", [s["name"] for s in starts(CITY_ISLAND)])
        self.assertIn("175 St", [s["name"] for s in starts(FORT_LEE)])

    def test_the_city_line_on_land_still_works(self):
        self.assertIn("Riverdale", [s["name"] for s in starts(YONKERS)])
        self.assertTrue(starts(ELMONT))


class PlannerTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def timed(self, **ask):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(depart=WEDNESDAY_10AM, live=False, table=self.table, **ask)

    def walks(self, answer):
        return [leg for o in answer["options"] for leg in o["legs"] if leg.get("kind") == "walk"]

    def test_jersey_city_to_wtc_is_no_route_not_a_swim(self):
        self.assertEqual(self.timed(location=JERSEY_CITY, goal_point=WTC)["options"], [])
        self.assertEqual(tr.plan_trip(location=JERSEY_CITY, goal_point=WTC)["options"], [])

    def test_governors_island_to_times_sq_is_no_route(self):
        # No timed trip (None hands over to the typical-times planner, which has nothing either)
        self.assertFalse((self.timed(location=GOVERNORS_ISLAND, goal="317") or {}).get("options"))
        self.assertEqual(tr.plan_trip(location=GOVERNORS_ISLAND, goal="317")["options"], [])

    def test_ending_across_the_water_is_no_route_too(self):
        self.assertEqual(self.timed(start="317", goal_point=JERSEY_CITY)["options"], [])

    def test_an_ordinary_trip_still_plans(self):
        answer = self.timed(location=(40.7527, -73.9772), goal_point=(40.6782, -73.9442))  # Grand Central -> Crown Heights
        self.assertTrue(answer["options"])


class BusEndTests(SimpleTestCase):
    def test_no_bus_stop_across_the_hudson(self):
        # The M20's Vesey St/North End Av stop was a 29 minute walk "from" Jersey City.
        class Schedule:
            stops = {"bpc": ("Vesey St/North End Av", 40.7148, -74.0158), "jc": ("Made-up Jersey City stop", 40.7180, -74.0420)}

            def near(self, point, metres, limit=None):
                return sorted((buses._metres(point, s[1:3]), sid) for sid, s in self.stops.items())

        schedule = Schedule()
        kept = landmass.nearest_shore(JERSEY_CITY, schedule.near(JERSEY_CITY, 3000), lambda f: schedule.stops[f[1]][1:3])
        self.assertEqual([sid for _, sid in kept], ["jc"])


class WalkApiTests(SimpleTestCase):
    """Codex on #270: with the walking router down, /api/walk/ estimated 3,363 m straight across the Hudson
    (Jersey City <-> WTC) and 1,930 m across the harbour (Governors Island <-> Whitehall), and the page showed it."""

    WHITEHALL = (40.7031, -74.0131)

    def setUp(self):
        from django.core.cache import cache
        import time
        from myapp import walking
        walking._answers.clear()
        cache.clear()
        walking._tally.clear()
        walking._flushed[0] = time.time()
        self.walking = walking

    def get(self, a, b):
        return self.client.get("/api/walk/", {"from": f"{a[0]},{a[1]}", "to": f"{b[0]},{b[1]}"})

    def test_router_down_across_water_is_no_walk_both_ways(self):
        with patch.object(self.walking, "fetch", side_effect=OSError("down")):
            for a, b in ((JERSEY_CITY, WTC), (WTC, JERSEY_CITY), (GOVERNORS_ISLAND, self.WHITEHALL), (self.WHITEHALL, GOVERNORS_ISLAND)):
                response = self.get(a, b)
                self.assertEqual(response.status_code, 503, (a, b))
                self.assertTrue(response.json()["across_water"])
                self.assertNotIn("geometry", response.json())
                self.assertEqual(response["Cache-Control"], "no-store")

    def test_busy_across_water_is_no_walk_either(self):
        with patch.object(self.walking, "_over_limit", return_value=True):
            self.assertEqual(self.get(JERSEY_CITY, WTC).status_code, 503)

    def test_an_estimate_across_a_bridge_is_refused_too(self):
        # City Island -> Pelham Bay Park is a real walk over the bridge, but the straight line isn't it
        with patch.object(self.walking, "fetch", side_effect=OSError("down")):
            self.assertEqual(self.get(CITY_ISLAND, (40.8526, -73.8282)).status_code, 503)

    def test_same_land_still_gets_a_labelled_estimate(self):
        with patch.object(self.walking, "fetch", side_effect=OSError("down")):
            data = self.get((40.7580, -73.9855), (40.7527, -73.9772)).json()
        self.assertTrue(data["estimated"])

    def test_a_routed_walk_over_a_bridge_is_kept(self):
        routed = {"code": "Ok", "routes": [{"distance": 1900.0, "duration": 1400.0,
                  "geometry": {"coordinates": [[-73.7868, 40.8468], [-73.8050, 40.8500], [-73.8282, 40.8526]]},
                  "legs": [{"steps": [{"name": "City Island Road", "distance": 1900, "duration": 1400,
                                       "maneuver": {"type": "depart", "modifier": "", "location": [-73.7868, 40.8468]}}]}]}]}
        with patch.object(self.walking, "fetch", return_value=routed):
            data = self.get(CITY_ISLAND, (40.8526, -73.8282)).json()
        self.assertFalse(data["estimated"])

    def test_the_router_coming_back_gives_a_route(self):
        routed = {"code": "Ok", "routes": [{"distance": 1500.0, "duration": 1100.0,
                  "geometry": {"coordinates": [[-73.9660, 40.8510], [-73.9398, 40.8472]]},
                  "legs": [{"steps": [{"name": "George Washington Bridge", "distance": 1500, "duration": 1100,
                                       "maneuver": {"type": "depart", "modifier": "", "location": [-73.9660, 40.8510]}}]}]}]}
        with patch.object(self.walking, "fetch", side_effect=OSError("down")):
            self.assertEqual(self.get(FORT_LEE, (40.8472, -73.9398)).status_code, 503)
        with patch.object(self.walking, "fetch", return_value=routed):
            self.assertFalse(self.get(FORT_LEE, (40.8472, -73.9398)).json()["estimated"])


class SharedRefreshTests(SimpleTestCase):
    """Codex on #270: a second caller waiting on the first one's router call read the cache without checking its
    age, so when the refresh failed it got an expired route, served as 200 for a day."""

    TIMES_SQ, BRYANT_PARK = (40.7580, -73.9855), (40.7536, -73.9832)
    OLD = {"estimated": False, "source": "osrm-foot", "distance_m": 1, "duration_s": 1, "geometry": [], "steps": []}
    NEW = {"code": "Ok", "routes": [{"distance": 600.0, "duration": 450.0,
           "geometry": {"coordinates": [[-73.9855, 40.7580], [-73.9832, 40.7536]]},
           "legs": [{"steps": [{"name": "6 Av", "distance": 600, "duration": 450,
                                "maneuver": {"type": "depart", "modifier": "", "location": [-73.9855, 40.7580]}}]}]}]}

    def setUp(self):
        import time
        from myapp import walking
        walking._answers.clear()
        walking._inflight.clear()
        self.walking = walking
        self.time = time

    def two_callers(self, a, b, outcome):
        """The first caller's router call waits until the second caller is waiting on it, then gives `outcome`."""
        import threading
        walking, key = self.walking, (a, b)
        walking._answers[key] = (self.time.time() - walking.CACHE_SECONDS - 20, self.OLD)
        ready, entered, answers = threading.Event(), threading.Event(), {}

        class Spy(threading.Event):
            def wait(self, timeout=None):
                entered.set()
                return super().wait(timeout)

        def fetch(_a, _b):
            walking._inflight[key] = Spy()
            ready.set()
            self.assertTrue(entered.wait(5))
            if isinstance(outcome, Exception):
                raise outcome
            return outcome

        def call(name):
            try:
                answers[name] = walking.walk(a, b)
            except walking.AcrossWater as e:
                answers[name] = e

        with patch.object(walking, "fetch", side_effect=fetch):
            first = threading.Thread(target=call, args=("first",))
            first.start()
            self.assertTrue(ready.wait(5))
            second = threading.Thread(target=call, args=("second",))
            second.start()
            first.join(5)
            second.join(5)
        return answers

    def test_a_failed_refresh_gives_both_callers_an_estimate(self):
        answers = self.two_callers(self.TIMES_SQ, self.BRYANT_PARK, OSError("down"))
        for name in ("first", "second"):
            self.assertTrue(answers[name]["estimated"], name)
            self.assertIsNot(answers[name], self.OLD)

    def test_a_failed_refresh_across_water_is_no_walk_for_either(self):
        # City Island -> Pelham Bay Park: the router may route it over the bridge, but the straight-line estimate after
        # a failed refresh is refused, and neither caller gets the expired route
        answers = self.two_callers(CITY_ISLAND, (40.8526, -73.8282), OSError("down"))
        self.assertIsInstance(answers["first"], self.walking.AcrossWater)
        self.assertIsInstance(answers["second"], self.walking.AcrossWater)

    def test_open_water_never_reaches_the_cache_or_the_router(self):
        # A4-03: Jersey City -> WTC has no walk at all, so not even a cached or fresh routed answer is used
        key = (JERSEY_CITY, WTC)
        self.walking._answers[key] = (self.time.time(), self.OLD)
        with patch.object(self.walking, "fetch") as fetch:
            with self.assertRaises(self.walking.AcrossWater):
                self.walking.walk(*key)
        fetch.assert_not_called()

    def test_a_successful_refresh_is_shared(self):
        answers = self.two_callers(self.TIMES_SQ, self.BRYANT_PARK, self.NEW)
        self.assertEqual(answers["first"]["distance_m"], 600)
        self.assertIs(answers["second"], answers["first"])


class NoStationButABusOrFerryTests(SimpleTestCase):
    """Account 3 on #270 (8175702090): with no station on foot at one end, plan_timed returned "no route" before it
    looked at buses, so Long Island City <-> Rikers (Q100) and Staten Island <-> Bayonne (S89) were lost."""

    LIC, RIKERS = (40.7447, -73.9485), (40.7880, -73.8845)
    ELTINGVILLE, BAYONNE = (40.5445, -74.1650), (40.6710, -74.1075)
    PIER_11 = (40.7032, -74.0065)

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        cls.buses = buses.load()

    def timed(self, hour=10, **ask):
        with patch("myapp.timetable.current", return_value=self.table), patch("myapp.buses.current", return_value=self.buses), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(depart=datetime(2017, 7, 12, hour, 0, tzinfo=timetable.NEW_YORK), live=False,
                                      table=self.table, **ask)

    def rides(self, answer):
        return [[leg["route"] for leg in o["legs"] if leg["kind"] == "ride"] for o in answer["options"]]

    def test_rikers_island_by_the_q100_both_ways(self):
        for ask in (dict(location=self.LIC, goal_point=self.RIKERS), dict(location=self.RIKERS, goal_point=self.LIC)):
            rides = self.rides(self.timed(**ask))
            self.assertTrue(rides and all("Q100" in r for r in rides), (ask, rides))

    def test_bayonne_by_the_s89_both_ways(self):
        for hour, ask in ((7, dict(location=self.ELTINGVILLE, goal_point=self.BAYONNE)),
                          (17, dict(location=self.BAYONNE, goal_point=self.ELTINGVILLE))):
            rides = self.rides(self.timed(hour=hour, **ask))
            self.assertIn(["S89"], rides, ask)

    def test_jersey_city_still_has_nothing_to_board(self):
        self.assertEqual(self.timed(location=JERSEY_CITY, goal_point=WTC)["options"], [])

    def test_a_ferry_only_end_still_plans(self):
        # Governors Island has no station or bus on foot: NYC Ferry is its way (the bundled ferry schedule doesn't
        # cover 2017, so a one-trip stand-in from the island's landing to Pier 11).
        from myapp import router
        ferry = router.Route("NYCF-SB", "0", ["NF65", "NF87"], [0, 420], [10 * 3600 + 15 * 60], "Wall St/Pier 11",
                             mode=planner.FERRY_MODE)
        with patch.object(planner, "_ferry_extras", side_effect=lambda ctx, a, b: (
                [ferry], [("NF65", 240)] if a else [], {"NF87": 60} if b else {}, {})):
            answer = self.timed(location=GOVERNORS_ISLAND, goal_point=self.PIER_11, modes=["subway", "ferry"])
        self.assertIn(["NYCF-SB"], self.rides(answer))


class TypicalBusEndTests(SimpleTestCase):
    """The typical-times planner (right after a wake) with its buses on, as /api/trip/ calls it (CL-55)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.buses = buses.load()

    def typical(self, hour, **ask):
        with patch("myapp.buses.current", return_value=self.buses):
            return tr.plan_trip(buses=True, when=datetime(2026, 12, 30, hour, 0, tzinfo=timetable.NEW_YORK), **ask)

    def routes(self, answer):
        return [[leg.get("route") for leg in o["legs"] if leg["kind"] == "ride"] for o in answer["options"]]

    def test_rikers_and_bayonne_both_ways(self):
        lic, rikers = NoStationButABusOrFerryTests.LIC, NoStationButABusOrFerryTests.RIKERS
        eltingville, bayonne = NoStationButABusOrFerryTests.ELTINGVILLE, NoStationButABusOrFerryTests.BAYONNE
        for hour, a, b, line in ((7, lic, rikers, "Q100"), (7, rikers, lic, "Q100"), (7, eltingville, bayonne, "S89"),
                                 (17, bayonne, eltingville, "S89")):
            routes = self.routes(self.typical(hour, location=a, goal_point=b))
            self.assertTrue(routes and all(line in r for r in routes), (a, b, routes))

    def test_jersey_city_still_has_nothing(self):
        self.assertEqual(self.typical(10, location=JERSEY_CITY, goal_point=WTC)["options"], [])


class RoutedAnswerIsAWalkTests(SimpleTestCase):
    """A4-03 (Account 4's audit; Codex's FAIL on e0cc6f4, #3 8195094712): with the router up, an answer with a ferry step,
    or one snapped 1,288 m away across the harbour, came back as a checked walk ("20 min · Walking is faster")."""

    WHITEHALL = (40.7031, -74.0131)
    MIDTOWN_A, MIDTOWN_B = (40.7580, -73.9855), (40.7536, -73.9832)

    def setUp(self):
        import time
        from django.core.cache import cache
        from myapp import walking
        walking._answers.clear()
        cache.clear()
        walking._tally.clear()
        walking._flushed[0] = time.time()
        self.walking = walking

    @staticmethod
    def route(start, end, mode="walking", metres=1600):
        coords = [[start[1], start[0]], [end[1], end[0]]]
        step = {"name": "Harbor connection", "distance": metres, "duration": metres * 0.75, "mode": mode,
                "maneuver": {"type": "depart", "modifier": "", "location": coords[0]}}
        return {"distance": metres, "duration": metres * 0.75, "geometry": {"coordinates": coords}, "legs": [{"steps": [step]}]}

    def get(self, a, b, routes):
        with patch.object(self.walking, "fetch", return_value={"code": "Ok", "routes": routes}), \
                patch.object(self.walking, "_over_limit", return_value=False):
            return self.client.get("/api/walk/", {"from": f"{a[0]},{a[1]}", "to": f"{b[0]},{b[1]}", "v": "2"})

    def test_governors_island_to_whitehall_is_no_walk_whatever_the_router_says(self):
        for routes in ([self.route(GOVERNORS_ISLAND, self.WHITEHALL, mode="ferry")],
                       [self.route((40.7010, -74.0150), self.WHITEHALL)],  # snapped 1,288 m away, on Manhattan
                       [self.route(GOVERNORS_ISLAND, self.WHITEHALL)]):    # even a clean-looking walk: there's none
            for a, b in ((GOVERNORS_ISLAND, self.WHITEHALL), (self.WHITEHALL, GOVERNORS_ISLAND)):
                self.walking._answers.clear()
                response = self.get(a, b, routes)
                self.assertEqual(response.status_code, 503, (a, b))
                self.assertTrue(response.json()["across_water"])
                self.assertEqual(response["Cache-Control"], "no-store")

    def test_a_ferry_step_is_not_a_walk_on_one_piece_of_land(self):
        # same land, so with no walkable route the answer is the labelled estimate, never the ferry route
        response = self.get(self.MIDTOWN_A, self.MIDTOWN_B, [self.route(self.MIDTOWN_A, self.MIDTOWN_B, mode="ferry", metres=600)])
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["estimated"])
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertNotIn((self.MIDTOWN_A, self.MIDTOWN_B), self.walking._answers)

    def test_an_end_snapped_too_far_is_not_this_walk(self):
        far = (self.MIDTOWN_A[0] + 0.004, self.MIDTOWN_A[1])  # ~445 m north
        response = self.get(self.MIDTOWN_A, self.MIDTOWN_B, [self.route(far, self.MIDTOWN_B, metres=900)])
        self.assertTrue(response.json()["estimated"])

    def test_a_bad_alternative_is_dropped_and_the_good_route_kept(self):
        good = self.route(self.MIDTOWN_A, self.MIDTOWN_B, metres=600)
        ferry = self.route(self.MIDTOWN_A, self.MIDTOWN_B, mode="ferry", metres=650)
        data = self.get(self.MIDTOWN_A, self.MIDTOWN_B, [good, ferry]).json()
        self.assertFalse(data["estimated"])
        self.assertEqual(data["alternatives"], [])
        # and a good alternative behind a bad first answer becomes the route
        data = self.get((40.7581, -73.9856), self.MIDTOWN_B, [ferry, good]).json()
        self.assertFalse(data["estimated"])
        self.assertEqual(data["distance_m"], 600)

    def test_a_routed_walk_over_a_bridge_is_kept(self):
        pelham = (40.8526, -73.8282)
        for a, b in ((CITY_ISLAND, pelham), (pelham, CITY_ISLAND)):
            data = self.get(a, b, [self.route(a, b, metres=1900)]).json()
            self.assertFalse(data["estimated"], (a, b))
