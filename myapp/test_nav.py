"""Door-to-door navigation: entrance/exit data covers every MTA entrance and picks the near one."""
import json

from django.test import SimpleTestCase

from . import transit
from .map_data import distance_km

BARCLAYS_CENTER = {"lat": 40.6826, "lon": -73.9754, "name": "Barclays Center"}


class EntranceDataTests(SimpleTestCase):
    def test_every_mta_entrance_row_was_used(self):
        # data.ny.gov returns 1,000 rows unless asked for more; the MTA lists ~2,100 entrances.
        data = json.loads(transit.EXITS_PATH.read_text())
        self.assertGreater(sum(len(v) for v in data["exits"].values()), 1900)
        self.assertGreater(len(data["complexes"]), 450)

    def test_exit_for_barclays_center_is_the_plaza_not_4th_avenue(self):
        door = transit.door("338", BARCLAYS_CENTER, entering=False)
        self.assertLess(distance_km((door["lat"], door["lon"]), (BARCLAYS_CENTER["lat"], BARCLAYS_CENTER["lon"])), 0.2)

    def test_step_free_still_uses_an_elevator(self):
        door = transit.door("338", BARCLAYS_CENTER, entering=False, step_free=True)
        self.assertEqual(door["kind"], "elevator")


from unittest.mock import patch  # noqa: E402

from . import places_api  # noqa: E402

GEOSEARCH_REVERSE = {"features": [{"geometry": {"coordinates": [-73.98658, 40.69425]},
                                   "properties": {"name": "6 METROTECH CENTER", "borough": "Brooklyn", "layer": "address"}}]}
OVERPASS_CAFES = {"elements": [
    {"type": "node", "lat": 40.6950, "lon": -73.9860, "tags": {"amenity": "cafe", "name": "Near Cafe", "addr:housenumber": "1", "addr:street": "Jay St"}},
    {"type": "way", "center": {"lat": 40.6990, "lon": -73.9870}, "tags": {"amenity": "cafe", "name": "Far Cafe"}},
    {"type": "node", "lat": 40.6951, "lon": -73.9861, "tags": {"amenity": "cafe"}},  # no name: skipped
]}


class ReverseGeocodeTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        places_api._answers.clear()
        cache.clear()

    def test_address_at_a_point(self):
        with patch.object(places_api, "fetch_geosearch_reverse", return_value=GEOSEARCH_REVERSE) as nyc, \
                patch.object(places_api, "fetch_photon_reverse") as osm:
            data = self.client.get("/api/reverse/", {"lat": "40.69420", "lon": "-73.98660"}).json()
            self.client.get("/api/reverse/", {"lat": "40.69421", "lon": "-73.98661"})  # same 10 m cell: cached
        self.assertEqual(data["place"]["name"], "6 Metrotech Center")
        self.assertEqual(data["place"]["label"], "Brooklyn")
        self.assertEqual(nyc.call_count, 1)
        osm.assert_not_called()

    def test_falls_back_to_openstreetmap_and_reports_outages(self):
        photon = {"features": [{"geometry": {"coordinates": [-73.9866, 40.6943]},
                                "properties": {"name": "NYU Tandon", "street": "Jay Street", "housenumber": "6", "city": "New York"}}]}
        with patch.object(places_api, "fetch_geosearch_reverse", side_effect=OSError("down")), \
                patch.object(places_api, "fetch_photon_reverse", return_value=photon):
            self.assertEqual(self.client.get("/api/reverse/", {"lat": "40.6942", "lon": "-73.9866"}).json()["place"]["name"], "NYU Tandon")
        places_api._answers.clear()
        with patch.object(places_api, "fetch_geosearch_reverse", side_effect=OSError), \
                patch.object(places_api, "fetch_photon_reverse", side_effect=OSError):
            self.assertEqual(self.client.get("/api/reverse/", {"lat": "40.70", "lon": "-73.99"}).status_code, 503)

    def test_far_away_answers_and_bad_points(self):
        far = {"features": [{"geometry": {"coordinates": [-73.95, 40.72]}, "properties": {"name": "Elsewhere"}}]}
        with patch.object(places_api, "fetch_geosearch_reverse", return_value=far), \
                patch.object(places_api, "fetch_photon_reverse", return_value={"features": []}):
            self.assertIsNone(self.client.get("/api/reverse/", {"lat": "40.69", "lon": "-73.99"}).json()["place"])
        self.assertEqual(self.client.get("/api/reverse/", {"lat": "51.5", "lon": "-0.12"}).status_code, 400)


class NearbyTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        places_api._answers.clear()
        cache.clear()

    def test_nearest_first_named_only_cached(self):
        with patch.object(places_api, "fetch_overpass", return_value=OVERPASS_CAFES) as fetch:
            data = self.client.get("/api/nearby/", {"lat": "40.6942", "lon": "-73.9866", "kind": "cafe"}).json()
            self.client.get("/api/nearby/", {"lat": "40.6943", "lon": "-73.9867", "kind": "cafe"})
        self.assertEqual([p["name"] for p in data["places"]], ["Near Cafe", "Far Cafe"])
        self.assertEqual(data["places"][0]["label"], "1 Jay St")
        self.assertLess(data["places"][0]["distance_m"], data["places"][1]["distance_m"])
        self.assertEqual(fetch.call_count, 1)
        self.assertIn("around:700", fetch.call_args[0][0])

    def test_bad_kind_and_outage(self):
        self.assertEqual(self.client.get("/api/nearby/", {"lat": "40.69", "lon": "-73.98", "kind": "casino"}).status_code, 400)
        with patch.object(places_api, "fetch_overpass", side_effect=OSError("busy")):
            self.assertEqual(self.client.get("/api/nearby/", {"lat": "40.69", "lon": "-73.98", "kind": "park"}).status_code, 503)
