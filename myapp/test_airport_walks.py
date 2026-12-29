"""/api/walk/ at JFK (C09, Codex on #273): nobody walks from a terminal to another one or out to the street, whatever
the walking router, the cache or the estimate says. A walk along one terminal's own frontage is still a walk."""
import time
from itertools import permutations
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from . import airtrain, walking

TERMINALS = airtrain.TERMINAL_POINTS
HOWARD_BEACH = (40.6605, -73.8302)
JAMAICA = (40.7004, -73.8080)
CARGO_AREA = (40.6600, -73.7780)
T8_FRONTAGE = (40.6470, -73.7893)
TIMES_SQ, GRAND_CENTRAL = (40.7580, -73.9855), (40.7527, -73.9772)
ROUTED = {"code": "Ok", "routes": [{"distance": 900, "duration": 700, "geometry": {"coordinates": [[-73.78, 40.64], [-73.79, 40.65]]},
                                    "legs": [{"steps": []}]}]}


class AirportWalkTests(SimpleTestCase):
    def setUp(self):
        walking._answers.clear()
        cache.clear()
        walking._tally.clear()
        walking._flushed[0] = time.time()

    def get(self, a, b):
        return self.client.get("/api/walk/", {"from": f"{a[0]},{a[1]}", "to": f"{b[0]},{b[1]}"})

    def refused(self, a, b):
        response = self.get(a, b)
        self.assertEqual(response.status_code, 404, (a, b))
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertTrue(response.json()["no_walk"])
        self.assertNotIn("geometry", response.json())

    def test_no_walk_between_any_two_terminals(self):
        with patch.object(walking, "fetch", return_value=ROUTED) as fetch:
            for a, b in permutations(TERMINALS.values(), 2):
                self.refused(a, b)
        fetch.assert_not_called()

    def test_no_walk_between_a_terminal_and_the_streets_both_ways(self):
        with patch.object(walking, "fetch", return_value=ROUTED) as fetch:
            for terminal in TERMINALS.values():
                for street in (HOWARD_BEACH, JAMAICA, CARGO_AREA):
                    if walking.km_between(terminal, street) > walking.MAX_WALK_KM:
                        continue
                    self.refused(terminal, street)
                    self.refused(street, terminal)
        fetch.assert_not_called()

    def test_refused_with_the_router_down_and_over_the_limit(self):
        with patch.object(walking, "fetch", side_effect=OSError("down")):
            self.refused(TERMINALS["1"], TERMINALS["8"])
            with patch.object(walking, "_over_limit", return_value=True):
                self.refused(TERMINALS["4"], HOWARD_BEACH)

    def test_a_walk_cached_before_the_guard_is_not_served(self):
        a, b = (walking.parse_point("%s,%s" % p) for p in (TERMINALS["4"], HOWARD_BEACH))
        walking._answers[(a, b)] = (time.time(), {"estimated": False, "geometry": [[1, 2], [3, 4]], "steps": []})
        self.refused(TERMINALS["4"], HOWARD_BEACH)

    def test_along_one_terminal_is_still_a_walk_both_ways(self):
        with patch.object(walking, "fetch", side_effect=OSError("down")):
            for a, b in ((TERMINALS["8"], T8_FRONTAGE), (T8_FRONTAGE, TERMINALS["8"])):
                response = self.get(a, b)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.json()["estimated"])

    def test_the_rest_of_the_city_is_unchanged(self):
        # a routed answer that starts and ends where asked: since A4-03, a route snapped far from the asked points (the
        # shared ROUTED fixture is drawn at JFK) isn't taken as the walk
        def routed(a, b):
            return {**ROUTED, "routes": [{**ROUTED["routes"][0], "geometry": {"coordinates": [[a[1], a[0]], [b[1], b[0]]]}}]}
        with patch.object(walking, "fetch", side_effect=routed):
            for a, b in ((TIMES_SQ, GRAND_CENTRAL), (HOWARD_BEACH, (40.6650, -73.8300))):
                response = self.get(a, b)
                self.assertEqual(response.status_code, 200)
                self.assertFalse(response.json()["estimated"])
