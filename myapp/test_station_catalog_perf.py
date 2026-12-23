from unittest.mock import patch

from django.http import JsonResponse
from django.test import SimpleTestCase

from . import stations


class StationCatalogTests(SimpleTestCase):
    def setUp(self):
        stations.catalog.cache_clear()
        self.addCleanup(stations.catalog.cache_clear)

    def test_identical_bytes_isolated_headers_and_no_repeat_serialization(self):
        expected = JsonResponse(stations.catalog()).content
        with patch.object(stations, "JsonResponse", wraps=JsonResponse) as encode:
            first = self.client.get("/api/stations/")
            first["X-Test"] = "private"
            second = self.client.get("/api/stations/")
            self.assertEqual(encode.call_count, 1)
        self.assertEqual(first.content, expected)
        self.assertEqual(second.content, expected)
        self.assertEqual(second["Content-Type"], "application/json")
        self.assertNotIn("X-Test", second)

    def test_import_invalidates_bytes_and_both_indexes(self):
        original = '{"stations":[{"id":"1","name":"Park"},{"id":"2","name":"PARK"}]}'
        replacement = '{"stations":[{"id":"3","name":"Park"}]}'
        with patch("pathlib.Path.read_text", side_effect=[original, replacement]):
            self.assertIsNone(stations.resolve_name("park"))
            self.assertEqual(stations.station_by_id("1")["name"], "Park")
            first = self.client.get("/api/stations/")
            stations.catalog.cache_clear()
            self.assertIsNone(stations.station_by_id("1"))
            self.assertEqual(stations.resolve_name("PARK")["id"], "3")
            second = self.client.get("/api/stations/")
            self.assertNotEqual(first.content, second.content)
            self.assertEqual(second.json(), stations.catalog())
