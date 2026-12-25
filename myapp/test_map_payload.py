"""Static map contract and deterministic work budgets, independent of CI speed."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.test import RequestFactory, SimpleTestCase
from django.utils.cache import set_response_etag

from . import map_data as m


class MapPayloadTests(SimpleTestCase):
    def setUp(self):
        self.enterContext(patch.object(m, "_payload", None))
        self.request = RequestFactory().get("/api/map/")

    def test_one_body_fresh_headers_and_stable_etag(self):
        expected = m._serialize_map()
        with patch.object(m, "_serialize_map", wraps=m._serialize_map) as build:
            first = m.map_api(self.request)
            first["X-Request"] = "private"
            second = m.map_api(self.request)
        build.assert_called_once_with()
        self.assertNotIn("X-Request", second)
        self.assertEqual(first.content, expected)
        self.assertEqual(second.content, expected)
        self.assertLess(len(expected), 1024 * 1024)
        self.assertEqual(second["Cache-Control"], "public, max-age=3600")
        self.assertEqual(second["Content-Type"], "application/json")
        self.assertEqual(set_response_etag(first)["ETag"], set_response_etag(second)["ETag"])

    def test_cold_burst_has_one_build(self):
        gate = threading.Barrier(8, timeout=10)

        def slow_build():
            time.sleep(0.02)
            return b"{}"

        def get(_):
            gate.wait()
            return m.map_api(self.request).content

        with patch.object(m, "_serialize_map", side_effect=slow_build) as build:
            with ThreadPoolExecutor(8) as pool:
                self.assertEqual(list(pool.map(get, range(8))), [b"{}"] * 8)
            build.assert_called_once_with()

    def test_bad_build_releases_lock_and_retries(self):
        with patch.object(m, "_serialize_map", side_effect=[ValueError, b"ok"]) as build:
            with ThreadPoolExecutor(4) as pool:
                pending = [pool.submit(m._map_bytes) for _ in range(4)]
                results = [future.exception(timeout=10) or future.result() for future in pending]
            self.assertEqual(sum(isinstance(r, ValueError) for r in results), 1)
            self.assertEqual(results.count(b"ok"), 3)
            self.assertEqual(m._map_bytes(), b"ok")
            self.assertEqual(build.call_count, 2)

    def test_atomic_path_replacement_reloads_cached_source(self):
        self.addCleanup(m.route_paths.cache_clear)
        m.route_paths.cache_clear()
        with TemporaryDirectory() as folder:
            path = Path(folder) / "routes.json"
            with patch.object(m, "ROUTE_PATHS_PATH", path):
                for route in ("A", "B"):
                    tmp = path.with_suffix(".tmp")
                    tmp.write_text(json.dumps({"paths": [route]}))
                    tmp.replace(path)
                    self.assertEqual(json.loads(m._map_bytes())["paths"], [route])

    def test_all_inputs_invalidate_including_optional_bundle(self):
        versions = [None] * 5
        with patch.object(m, "_versions", side_effect=lambda: tuple(versions)), \
                patch.object(m, "_refresh_sources") as refresh, \
                patch.object(m, "_serialize_map", side_effect=[bytes([i]) for i in range(7)]):
            for i in range(7):
                if i:
                    versions[(i - 1) % 5] = i
                self.assertEqual(m._map_bytes(), bytes([i]))
                self.assertEqual(m._map_bytes(), bytes([i]))
            self.assertEqual(refresh.call_count, 6)

    def test_mid_build_change_retries_once_then_does_not_cache(self):
        with patch.object(m, "_versions", side_effect=[1, 2, 3, 3, 3, 3]), \
                patch.object(m, "_refresh_sources"), \
                patch.object(m, "_serialize_map", side_effect=[b"a", b"b", b"c"]):
            self.assertEqual(m._map_bytes(), b"b")
            self.assertEqual(m._map_bytes(), b"c")
            self.assertEqual(m._map_bytes(), b"c")

    def test_metro_north_removal_and_rebuild(self):
        from . import mnr, transit

        self.addCleanup(mnr.reset)
        self.addCleanup(transit.lines.cache_clear)
        self.addCleanup(transit.mnr_with_transfers.cache_clear)
        original = json.loads(m._map_bytes())
        self.assertTrue(original["mnr"])
        with TemporaryDirectory() as folder:
            missing = Path(folder) / "mnr.json.gz"
            with patch.object(mnr, "BUNDLED_PATH", missing):
                without = json.loads(m._map_bytes())
                self.assertFalse(without["mnr"])
                self.assertFalse(any(s.get("kind") == "mnr" for s in without["stations"]))
                self.assertFalse(original["mnr"].keys() & without["shapes"].keys())
        self.assertEqual(json.loads(m._map_bytes()), original)
