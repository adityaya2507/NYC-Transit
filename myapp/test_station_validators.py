"""HTTP revalidation for the bundled catalog only."""
import gzip
import hashlib
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

from django.http import JsonResponse
from django.test import RequestFactory, SimpleTestCase

from . import stations

URL = "/api/stations/"


class StationValidatorTests(SimpleTestCase):
    def setUp(self):
        stations.catalog.cache_clear()
        self.addCleanup(stations.catalog.cache_clear)

    def test_concurrent_first_responses_hash_once_per_revision(self):
        stations.catalog()  # Typical after a station lookup, before the first API read.
        request = RequestFactory().get(URL)
        workers = 8
        start = Barrier(workers, timeout=10)
        calls = []

        def digest(data):
            calls.append(len(data))
            return hashlib.sha256(data)

        def read():
            start.wait()
            return stations.stations_api(request)

        with patch.object(stations, "hashlib", SimpleNamespace(sha256=digest)):
            with ThreadPoolExecutor(workers) as pool:
                jobs = [pool.submit(read) for _ in range(workers)]
                responses = [job.result(timeout=10) for job in jobs]
            body = responses[0].content
            self.assertEqual(calls, [len(body)])
            tag = f'W/"{hashlib.sha256(body).hexdigest()}"'
            for response in responses:
                self.assertEqual(response.content, body)
                self.assertEqual(response["ETag"], tag)
            stations.catalog.cache_clear()
            self.assertEqual(stations.stations_api(request)["ETag"], tag)
            self.assertEqual(calls, [len(body), len(body)])

    def test_variants_share_weak_tag_and_revalidate_without_body(self):
        plain = self.client.get(URL)
        compressed = self.client.get(URL, HTTP_ACCEPT_ENCODING="gzip")
        self.assertEqual(plain.content, JsonResponse(stations.catalog()).content)
        self.assertEqual(compressed["Content-Encoding"], "gzip")
        self.assertEqual(gzip.decompress(compressed.content), plain.content)
        tag = plain["ETag"]
        self.assertTrue(tag.startswith('W/"'))
        self.assertEqual(compressed["ETag"], tag)
        for response in (plain, compressed):
            self.assertEqual(int(response["Content-Length"]), len(response.content))
            self.assertIn("Accept-Encoding", response["Vary"])
            self.assertEqual(response["Cache-Control"], "no-cache")
        for encoding in ("gzip", "identity"):
            for validator in (tag, tag[2:], f'"unrelated", {tag}', "*"):
                with self.subTest(encoding=encoding, validator=validator):
                    response = self.client.get(URL, HTTP_ACCEPT_ENCODING=encoding,
                                               HTTP_IF_NONE_MATCH=validator)
                    self.assertEqual(response.status_code, 304)
                    self.assertEqual(response.content, b"")
                    self.assertEqual(response["ETag"], tag)
                    self.assertEqual(response["Cache-Control"], "no-cache")
                    self.assertIn("Accept-Encoding", response["Vary"])
                    self.assertNotIn("Content-Encoding", response)
                    self.assertNotIn("Content-Length", response)
                    self.assertIn("X-Content-Type-Options", response)

    def test_reload_same_bytes_then_replace(self):
        with patch.object(stations, "CATALOG_PATH") as path:
            path.read_text.return_value = '{"stations": []}'
            tag = self.client.get(URL)["ETag"]
            stations.catalog.cache_clear()
            self.assertEqual(self.client.get(URL, HTTP_IF_NONE_MATCH=tag).status_code, 304)
            path.read_text.return_value = '{"stations": [{"id": "new"}]}'
            stations.catalog.cache_clear()
            changed = self.client.get(URL, HTTP_IF_NONE_MATCH=tag)
            self.assertEqual(changed.status_code, 200)
            self.assertEqual(changed.json(), {"stations": [{"id": "new"}]})
            self.assertNotEqual(changed["ETag"], tag)

    def test_validator_cannot_override_method_or_precondition(self):
        tag = self.client.get(URL)["ETag"]
        self.assertEqual(self.client.post(URL, HTTP_IF_NONE_MATCH=tag).status_code, 405)
        self.assertEqual(self.client.get(URL, HTTP_IF_MATCH='"old"', HTTP_IF_NONE_MATCH=tag).status_code, 412)
        self.assertEqual(self.client.get(URL, HTTP_IF_NONE_MATCH="malformed").status_code, 200)
