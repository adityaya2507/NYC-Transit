"""Metro-North on the map (CL-09 stage 3): stations, line shapes and station popups' data."""

from unittest import mock

from django.test import SimpleTestCase

from myapp import arrivals, mnr
from myapp import transit as tr


def _clear():
    mnr.reset()
    for fn in (tr.lines, tr._stations, tr._graph, tr.lirr_with_transfers, tr.mnr_with_transfers):
        fn.cache_clear()


class MetroNorthMapTests(SimpleTestCase):
    def setUp(self):
        _clear()

    tearDown = setUp

    def get_map(self):
        response = self.client.get("/api/map/", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_map_has_metro_north_stations_with_subway_transfers(self):
        data = self.get_map()
        mn = {s["id"]: s for s in data["stations"] if s.get("kind") == "mnr"}
        self.assertEqual(len(mn), len(tr.mnr_stations()))
        gct = mn["MN1"]
        self.assertEqual(gct["name"], "Grand Central")
        self.assertEqual(gct["borough"], "Metro-North")
        self.assertTrue({"4", "5", "6", "7", "GS"} <= set(gct["subway"]))
        self.assertIn(gct["accessibility"], ("ADA accessible", "Accessibility not reported"))

    def test_map_has_all_six_line_shapes_and_names(self):
        data = self.get_map()
        self.assertEqual(sorted(data["mnr"]), [f"MNR-{n}" for n in range(1, 7)])
        for route in data["mnr"]:
            self.assertTrue(data["shapes"].get(route), route)
            self.assertTrue(all(len(shape) >= 2 for shape in data["shapes"][route]), route)

    def test_lirr_stations_still_there(self):
        kinds = {s.get("kind") for s in self.get_map()["stations"]}
        self.assertTrue({"lirr", "mnr"} <= kinds)

    def test_station_lookup_and_arrivals_endpoint_know_metro_north(self):
        arrivals._cache.clear()
        with mock.patch.object(arrivals, "fetch_feed", side_effect=OSError("offline in tests")):
            response = self.client.get("/api/arrivals/?station=MN1", HTTP_HOST="localhost")
        arrivals._cache.clear()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["station"]["name"], "Grand Central")
        self.assertFalse(response.json()["available"])  # feed down: not shown as live


class NotBuiltMapTests(SimpleTestCase):
    def test_without_data_the_map_has_no_metro_north(self):
        _clear()
        try:
            with mock.patch.object(tr, "_mnr_network", return_value={}):
                self.assertEqual(tr.mnr_with_transfers(), [])
        finally:
            _clear()
