"""Walking routes (/api/walk/): routed when the router answers, a labelled estimate when not."""
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from . import walking

OSRM_SAMPLE = {"code": "Ok", "routes": [{
    "distance": 1056.2, "duration": 846.5,
    "geometry": {"coordinates": [[-73.9855, 40.7580], [-73.9840, 40.7590], [-73.9772, 40.7527]]},
    "legs": [{"steps": [
        {"name": "7th Avenue", "distance": 120, "duration": 90, "maneuver": {"type": "depart", "modifier": "", "location": [-73.9855, 40.7580]}},
        {"name": "West 45th Street", "distance": 900, "duration": 720, "maneuver": {"type": "turn", "modifier": "left", "location": [-73.9840, 40.7590]}},
        {"name": "", "distance": 0, "duration": 0, "maneuver": {"type": "arrive", "modifier": "", "location": [-73.9772, 40.7527]}},
    ]}],
}]}
TIMES_SQ = "40.7580,-73.9855"
GRAND_CENTRAL = "40.7527,-73.9772"


class WalkingTests(SimpleTestCase):
    def setUp(self):
        walking._answers.clear()
        cache.clear()

    def test_routed_walk_with_steps_and_attribution(self):
        with patch.object(walking, "fetch", return_value=OSRM_SAMPLE) as fetch:
            data = self.client.get("/api/walk/", {"from": TIMES_SQ, "to": GRAND_CENTRAL}).json()
            again = self.client.get("/api/walk/", {"from": TIMES_SQ, "to": GRAND_CENTRAL}).json()
        self.assertEqual(fetch.call_count, 1)  # cached
        self.assertFalse(data["estimated"])
        self.assertEqual(data["distance_m"], 1056)
        self.assertEqual([s["type"] for s in data["steps"]], ["depart", "turn", "arrive"])
        self.assertEqual(data["steps"][1]["modifier"], "left")
        self.assertEqual(data["steps"][1]["at"], [40.759, -73.984])
        self.assertEqual(data["geometry"][0], [40.758, -73.9855])  # lat, lon
        self.assertIn("OpenStreetMap", data["attribution"])
        self.assertEqual(again, data)

    def test_router_down_gives_a_labelled_estimate(self):
        with patch.object(walking, "fetch", side_effect=OSError("down")):
            response = self.client.get("/api/walk/", {"from": TIMES_SQ, "to": GRAND_CENTRAL})
        data = response.json()
        self.assertTrue(data["estimated"])
        self.assertEqual(data["source"], "estimate")
        self.assertEqual(data["steps"], [])
        self.assertGreater(data["distance_m"], 800)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertNotIn(("40.758", "-73.9855"), walking._answers)  # estimates aren't cached

    def test_bad_input(self):
        for params in ({"from": "x", "to": GRAND_CENTRAL}, {"from": "51.5,-0.12", "to": GRAND_CENTRAL},
                       {"from": TIMES_SQ, "to": "40.60,-73.75"}):  # London; Far Rockaway is too far to walk
            self.assertEqual(self.client.get("/api/walk/", params).status_code, 400, params)

    def test_no_route_answer_is_an_estimate(self):
        with patch.object(walking, "fetch", return_value={"code": "NoRoute", "routes": []}):
            self.assertTrue(self.client.get("/api/walk/", {"from": TIMES_SQ, "to": GRAND_CENTRAL}).json()["estimated"])
