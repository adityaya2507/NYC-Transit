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

    def test_entire_bundled_catalog_matches_original_lookups(self):
        import json

        data = json.loads(stations.CATALOG_PATH.read_text())
        rows = data["stations"]
        self.assertGreater(sum(row["name"] == "23 St" for row in rows), 1)
        self.assertIsNone(stations.resolve_name("23 ST"))
        for row in rows:
            self.assertIsInstance(row["id"], str)
            self.assertEqual(stations.station_by_id(row["id"]), row)
            matches = [r for r in rows if r["name"].casefold() == row["name"].casefold()]
            self.assertEqual(stations.resolve_name(row["name"]), row if len(matches) == 1 else None)
        self.assertIsNone(stations.station_by_id(167))
        self.assertEqual(self.client.get("/api/stations/").content, JsonResponse(data).content)

    def test_simultaneous_first_requests_share_snapshot_and_encoding(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier, Event

        from django.test import RequestFactory

        workers = 8
        start = Barrier(workers, timeout=10)
        reading, release = Event(), Event()
        request = RequestFactory().get("/api/stations/")
        raw = stations.CATALOG_PATH.read_text()

        def read():
            reading.set()
            self.assertTrue(release.wait(10))
            return raw

        def fetch():
            start.wait()
            return stations.stations_api(request)

        with patch("pathlib.Path.read_text", side_effect=read) as load, \
                patch.object(stations, "JsonResponse", wraps=JsonResponse) as encode, \
                ThreadPoolExecutor(workers) as pool:
            jobs = [pool.submit(fetch) for _ in range(workers)]
            try:
                self.assertTrue(reading.wait(10))
            finally:
                release.set()
            responses = [job.result() for job in jobs]
            load.assert_called_once()
            self.assertEqual(encode.call_count, 1)
        self.assertEqual(len({id(r) for r in responses}), workers)
        self.assertEqual({r.content for r in responses}, {JsonResponse(stations.catalog()).content})

    def test_failed_first_load_is_retried(self):
        with patch("pathlib.Path.read_text", side_effect=[OSError, '{"stations":[]}']) as load:
            with self.assertRaises(OSError):
                stations.catalog()
            self.assertEqual(stations.catalog(), {"stations": []})
            self.assertEqual(load.call_count, 2)

    def test_clear_during_load_does_not_republish_old_data(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        reading, clearing = Event(), Event()

        def read_old():
            reading.set()
            self.assertTrue(clearing.wait(10))
            return '{"stations":[{"id":"old"}]}'

        def invalidate():
            clearing.set()
            stations.catalog.cache_clear()

        with patch("pathlib.Path.read_text", side_effect=read_old), ThreadPoolExecutor(2) as pool:
            old = pool.submit(stations.catalog)
            self.assertTrue(reading.wait(10))
            pool.submit(invalidate).result()
            self.assertEqual(old.result()["stations"][0]["id"], "old")
        with patch("pathlib.Path.read_text", return_value='{"stations":[{"id":"new"}]}'):
            self.assertEqual(stations.catalog()["stations"][0]["id"], "new")
