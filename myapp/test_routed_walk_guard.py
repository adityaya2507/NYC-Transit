"""A2-23 (Account 4's A4-03 audit, Codex on the safety candidate e0cc6f4): a routed answer is checked too.

With the walking router up, a made-up answer with a ferry step, or one starting 1,288 m away across the water, came back
from /api/walk/ as a checked walk (estimated false, cached for a day), and the planner showed "Walking is faster" from
Governors Island to the Battery. Now such a route is refused like a router failure, alternatives included, and never cached.
"""
import time
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from myapp import walking

GOVERNORS_ISLAND = (40.6895, -74.0168)
WHITEHALL = (40.7031, -74.0131)
ACROSS_THE_CHANNEL = (40.7010, -74.0150)  # 1,288 m from Governors Island, on the Manhattan side
CITY_ISLAND, PELHAM_BAY = (40.8468, -73.7868), (40.8526, -73.8282)
FORT_LEE, WASHINGTON_HEIGHTS = (40.8510, -73.9660), (40.8472, -73.9398)
TIMES_SQ, GRAND_CENTRAL = (40.7580, -73.9855), (40.7527, -73.9772)
ROOSEVELT_ISLAND, QUEENS_SHORE = (40.7640, -73.9460), (40.7640, -73.9445)  # 126 m apart, across the East River
ASTORIA = (40.7650, -73.9300)  # reached from Roosevelt Island over its bridge


def route(start, end, mode="walking", distance=1600, duration=1200, name="Harbor connection"):
    """One OSRM route from start to end ((lat, lon) each), one step in the given mode."""
    xy = [[start[1], start[0]], [end[1], end[0]]]
    step = {"mode": mode, "name": name, "distance": distance, "duration": duration,
            "maneuver": {"type": "depart", "modifier": "", "location": xy[0]}}
    return {"distance": distance, "duration": duration, "geometry": {"coordinates": xy}, "legs": [{"steps": [step]}]}


def answer(*routes):
    return {"code": "Ok", "routes": list(routes)}


class RoutedWalkGuardTests(SimpleTestCase):
    def setUp(self):
        walking._answers.clear()
        cache.clear()
        walking._tally.clear()
        walking._flushed[0] = time.time()

    def get(self, a, b):
        return self.client.get("/api/walk/", {"v": 3, "from": f"{a[0]},{a[1]}", "to": f"{b[0]},{b[1]}"})

    def assertNoWalk(self, response):
        self.assertEqual(response.status_code, 503)
        self.assertTrue(response.json()["across_water"])
        self.assertNotIn("geometry", response.json())
        self.assertEqual(response["Cache-Control"], "no-store")

    def test_a_ferry_step_across_the_harbour_is_no_walk_both_ways(self):
        for a, b in ((GOVERNORS_ISLAND, WHITEHALL), (WHITEHALL, GOVERNORS_ISLAND)):
            with patch.object(walking, "fetch", return_value=answer(route(a, b, mode="ferry"))):
                self.assertNoWalk(self.get(a, b))
        self.assertEqual(len(walking._answers), 0)

    def test_a_start_moved_across_the_water_is_no_walk_both_ways(self):
        with patch.object(walking, "fetch", return_value=answer(route(ACROSS_THE_CHANNEL, WHITEHALL))):
            self.assertNoWalk(self.get(GOVERNORS_ISLAND, WHITEHALL))
        with patch.object(walking, "fetch", return_value=answer(route(WHITEHALL, ACROSS_THE_CHANNEL))):
            self.assertNoWalk(self.get(WHITEHALL, GOVERNORS_ISLAND))
        self.assertEqual(len(walking._answers), 0)

    def test_a_refused_route_on_one_piece_of_land_is_a_labelled_estimate(self):
        for bad in (route(TIMES_SQ, GRAND_CENTRAL, mode="train"), route((40.7700, -73.9855), GRAND_CENTRAL)):
            walking._answers.clear()
            with patch.object(walking, "fetch", return_value=answer(bad)):
                response = self.get(TIMES_SQ, GRAND_CENTRAL)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["estimated"])
            self.assertEqual(response.json()["steps"], [])
            self.assertEqual(response["Cache-Control"], "no-store")
            self.assertEqual(len(walking._answers), 0)

    def test_a_refused_route_is_asked_again_next_time(self):
        good = answer(route(TIMES_SQ, GRAND_CENTRAL, distance=900, duration=700))
        with patch.object(walking, "fetch", side_effect=[answer(route(TIMES_SQ, GRAND_CENTRAL, mode="ferry")), good]) as fetch:
            self.assertTrue(self.get(TIMES_SQ, GRAND_CENTRAL).json()["estimated"])
            self.assertFalse(self.get(TIMES_SQ, GRAND_CENTRAL).json()["estimated"])
        self.assertEqual(fetch.call_count, 2)

    def test_a_refused_alternative_is_dropped_and_the_best_kept(self):
        best = route(TIMES_SQ, GRAND_CENTRAL, distance=900, duration=700)
        by_ferry = route(TIMES_SQ, GRAND_CENTRAL, mode="ferry", distance=950, duration=720)
        moved = route((40.7700, -73.9855), GRAND_CENTRAL, distance=980, duration=740)
        fine = route(TIMES_SQ, GRAND_CENTRAL, distance=1000, duration=760)
        with patch.object(walking, "fetch", return_value=answer(best, by_ferry, fine)):
            data = self.get(TIMES_SQ, GRAND_CENTRAL).json()
        self.assertFalse(data["estimated"])
        self.assertEqual([a["distance_m"] for a in data["alternatives"]], [1000])
        walking._answers.clear()
        with patch.object(walking, "fetch", return_value=answer(best, moved)):
            self.assertEqual(self.get(TIMES_SQ, GRAND_CENTRAL).json()["alternatives"], [])

    def test_a_walking_route_over_a_footpath_bridge_is_kept_both_ways(self):
        for a, b, name in ((CITY_ISLAND, PELHAM_BAY, "City Island Road"), (PELHAM_BAY, CITY_ISLAND, "City Island Road"),
                           (FORT_LEE, WASHINGTON_HEIGHTS, "George Washington Bridge"),
                           (WASHINGTON_HEIGHTS, FORT_LEE, "George Washington Bridge")):
            walking._answers.clear()
            with patch.object(walking, "fetch", return_value=answer(route(a, b, distance=1900, duration=1400, name=name))):
                response = self.get(a, b)
            self.assertEqual(response.status_code, 200, (a, b))
            self.assertFalse(response.json()["estimated"])
            self.assertEqual(response["Cache-Control"], "public, max-age=86400")

    def test_a_small_snap_to_the_street_is_fine(self):
        near = (TIMES_SQ[0] + 0.0015, TIMES_SQ[1])  # ~170 m, inside MAX_SNAP_M
        with patch.object(walking, "fetch", return_value=answer(route(near, GRAND_CENTRAL))):
            self.assertFalse(self.get(TIMES_SQ, GRAND_CENTRAL).json()["estimated"])

    def test_route_problem_names_the_reason(self):
        self.assertIsNone(walking.route_problem(route(TIMES_SQ, GRAND_CENTRAL), TIMES_SQ, GRAND_CENTRAL))
        self.assertIn("ferry", walking.route_problem(route(TIMES_SQ, GRAND_CENTRAL, mode="ferry"), TIMES_SQ, GRAND_CENTRAL))
        self.assertEqual(walking.route_problem(route(ACROSS_THE_CHANNEL, WHITEHALL), GOVERNORS_ISLAND, WHITEHALL),
                         "end moved too far")
        self.assertEqual(walking.route_problem({"legs": []}, TIMES_SQ, GRAND_CENTRAL), "no line")


class OpenWaterAndNarrowChannelTests(SimpleTestCase):
    """Account 2 and Codex on #287: a clean-looking walking route between points with no walkable land link (Governors
    Island <-> the Battery) still came back as a walk, and a snap across a channel narrower than MAX_SNAP_M passed."""

    setUp = RoutedWalkGuardTests.setUp
    get = RoutedWalkGuardTests.get
    assertNoWalk = RoutedWalkGuardTests.assertNoWalk

    def test_a_clean_walking_route_across_open_water_is_no_walk_both_ways(self):
        for a, b in ((GOVERNORS_ISLAND, WHITEHALL), (WHITEHALL, GOVERNORS_ISLAND)):
            walking._answers.clear()
            with patch.object(walking, "fetch", return_value=answer(route(a, b))) as fetch:
                self.assertNoWalk(self.get(a, b))
            fetch.assert_not_called()  # refused before the router is asked

    def test_open_water_never_serves_a_cached_route(self):
        cached = {"estimated": False, "source": "osrm-foot", "distance_m": 1, "duration_s": 1, "geometry": [], "steps": []}
        walking._answers[(GOVERNORS_ISLAND, WHITEHALL)] = (time.time(), cached)
        with patch.object(walking, "fetch") as fetch:
            with self.assertRaises(walking.AcrossWater):
                walking.walk(GOVERNORS_ISLAND, WHITEHALL)
        fetch.assert_not_called()

    def test_an_end_snapped_across_a_narrow_channel_is_refused(self):
        # Roosevelt Island -> Astoria is a real walk over the bridge, but a route starting on the Queens shore 126 m away
        # isn't it; with no walk left and a bridge in between, it's no walk rather than a straight line
        self.assertEqual(walking.route_problem(route(QUEENS_SHORE, ASTORIA), ROOSEVELT_ISLAND, ASTORIA), "end moved across water")
        with patch.object(walking, "fetch", return_value=answer(route(QUEENS_SHORE, ASTORIA))):
            self.assertNoWalk(self.get(ROOSEVELT_ISLAND, ASTORIA))
        with patch.object(walking, "fetch", return_value=answer(route(ROOSEVELT_ISLAND, ASTORIA, name="Roosevelt Island Bridge"))):
            self.assertFalse(self.get(ROOSEVELT_ISLAND, ASTORIA).json()["estimated"])  # the real bridge walk is kept
