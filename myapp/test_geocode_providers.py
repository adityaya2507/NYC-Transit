"""R19: provider outage / no-result behaviour for place search, fully mocked.

GeoSearch, Photon, Nominatim and Overpass are replaced at the fetch seam in
geocode.py / places_api.py, so no test touches the network. The point is that
"outage", "slow", "degraded" and "no such place" are never confused, a 429 is
honoured instead of retried, and a malformed payload from one provider never
discards a healthy provider's answers or becomes a 500.
"""
import json
import threading
import time
import urllib.error
from unittest.mock import Mock, patch

from django.core.cache import cache
from django.test import RequestFactory, SimpleTestCase

from . import geocode, places_api

ASTORIA = (40.7644, -73.9235)


def feature(name, lat=ASTORIA[0], lon=ASTORIA[1], **props):
    return {"geometry": {"coordinates": [lon, lat]},
            "properties": {"name": name, "state": "New York", "city": "New York",
                           "borough": "Queens", "layer": "venue", **props}}


def payload(*features):
    return {"features": list(features)}


EMPTY = payload()


def http_error(code):
    return urllib.error.HTTPError("https://provider.example/", code, "error",
                                  hdrs={"Retry-After": "30"}, fp=None)


def nominatim_row(name="Astoria"):
    return {"name": name, "lat": str(ASTORIA[0]), "lon": str(ASTORIA[1]),
            "type": "suburb", "category": "place", "address": {"suburb": "Astoria"}}


class ProviderTestCase(SimpleTestCase):
    def setUp(self):
        geocode.reset_providers()
        places_api._answers.clear()
        cache.clear()
        self.factory = RequestFactory()
        for target, kwargs in (
            (patch.object(geocode, "RETRY_PAUSE_SECONDS", 0), {}),
            (patch.object(geocode.spelling, "correct", return_value=None), {}),
            (patch.object(geocode, "add_transit_access", side_effect=lambda results: results), {}),
            # Batch E (#250) adds a local station fallback to geocode_api:
            # "astoria" would then be answered locally during an outage.
            # These tests pin the provider-outage contract itself, so the
            # local catalogue is explicitly empty here (create=True keeps
            # this working before #250 merges); the fallback's own degraded
            # behaviour is asserted in test_geocode_search_fixes.py.
            (patch.object(geocode, "local_station_search", return_value=[], create=True), {}),
        ):
            target.start()
            self.addCleanup(target.stop)
        self.addCleanup(geocode.reset_providers)
        self.addCleanup(places_api._answers.clear)

    def mock_providers(self, geosearch=None, photon=None, full=None):
        mocks = {}
        for name, seam, value in (("geosearch", "fetch_geosearch", geosearch),
                                  ("photon", "fetch", photon),
                                  ("full", "fetch_full", full)):
            mock = Mock(side_effect=value) if isinstance(value, BaseException) or callable(value) \
                else Mock(return_value=value)
            patcher = patch.object(geocode, seam, mock)
            patcher.start()
            self.addCleanup(patcher.stop)
            mocks[name] = mock
        return mocks

    def api(self, query, **params):
        request = self.factory.get("/api/geocode/", {"q": query, **params})
        response = geocode.geocode_api(request)
        return response, json.loads(response.content)


class QuickSearchOutageTests(ProviderTestCase):
    def test_geosearch_429_is_not_retried_and_photon_answers(self):
        mocks = self.mock_providers(geosearch=http_error(429),
                                    photon=payload(feature("Astoria Park")))
        report = {}
        results = geocode.quick_search("astoria", report=report)
        self.assertEqual([p["name"] for p in results], ["Astoria Park"])
        self.assertEqual(report["geosearch"], "error")
        self.assertEqual(mocks["geosearch"].call_count, 1, "a 429 must not be retried")
        # The breaker pauses GeoSearch at once: the next search does not ask it.
        report = {}
        geocode.quick_search("astoria park", report=report)
        self.assertEqual(report["geosearch"], "paused")
        self.assertEqual(mocks["geosearch"].call_count, 1)

    def test_photon_timeout_is_not_retried_and_geosearch_answers(self):
        mocks = self.mock_providers(geosearch=payload(feature("Astoria")),
                                    photon=TimeoutError("slow"))
        report = {}
        results = geocode.quick_search("astoria", report=report)
        self.assertEqual([p["name"] for p in results], ["Astoria"])
        self.assertEqual(report["photon"], "timeout")
        self.assertEqual(mocks["photon"].call_count, 1)

    def test_slow_photon_past_the_grace_period_is_paused(self):
        release = threading.Event()
        def slow_photon(*args, **kwargs):
            release.wait(5)
            return payload(feature("Late Place"))
        mocks = self.mock_providers(geosearch=payload(feature("Astoria")), photon=slow_photon)
        try:
            with patch.object(geocode, "PHOTON_GRACE_SECONDS", 0.05):
                report = {}
                results = geocode.quick_search("astoria", report=report)
                self.assertEqual([p["name"] for p in results], ["Astoria"])
                self.assertEqual(report["photon"], "timeout")
                report = {}
                geocode.quick_search("astoria park", report=report)
                self.assertEqual(report["photon"], "paused")
                self.assertEqual(mocks["photon"].call_count, 1, "paused Photon must not be asked")
        finally:
            release.set()
            time.sleep(0.3)  # let the late Photon thread finish before the next test

    def test_both_quick_providers_down_falls_back_to_nominatim_once(self):
        mocks = self.mock_providers(geosearch=OSError("down"), photon=TimeoutError("slow"),
                                    full=[nominatim_row()])
        report = {}
        results = geocode.quick_search("astoria", report=report)
        self.assertEqual([p["name"] for p in results], ["Astoria"])
        self.assertEqual(report["nominatim"], "ok")
        self.assertEqual(mocks["full"].call_count, 1)

    def test_every_provider_down_raises_instead_of_empty(self):
        self.mock_providers(geosearch=OSError("down"), photon=OSError("down"),
                            full=OSError("down"))
        with self.assertRaises(OSError):
            geocode.quick_search("astoria", report={})

    def test_empty_from_both_is_no_match_and_nominatim_is_not_asked(self):
        mocks = self.mock_providers(geosearch=EMPTY, photon=EMPTY, full=[nominatim_row()])
        report = {}
        self.assertEqual(geocode.quick_search("astoria", report=report), [])
        self.assertEqual(report, {"geosearch": "ok", "photon": "ok"})
        self.assertEqual(mocks["full"].call_count, 0)

    def test_malformed_json_from_one_provider_keeps_the_other(self):
        mocks = self.mock_providers(geosearch=ValueError("bad json"),
                                    photon=payload(feature("Astoria Park")))
        report = {}
        results = geocode.quick_search("astoria", report=report)
        self.assertEqual([p["name"] for p in results], ["Astoria Park"])
        self.assertEqual(report["geosearch"], "error")
        self.assertEqual(mocks["geosearch"].call_count, 2, "one retry after unparseable JSON")

    def test_malformed_shapes_are_provider_errors_not_500s(self):
        bad_payloads = [
            [], {"features": {"a": 1}}, {"features": [None]},
            {"features": [{"geometry": None, "properties": {"name": "X"}}]},
            {"features": [{"geometry": {"coordinates": ["x", "y"]}, "properties": {"name": "X"}}]},
            {"features": [{"geometry": {"coordinates": [-73.92]}, "properties": {"name": "X"}}]},
            {"features": [{"geometry": {"coordinates": [-73.92, 40.76]}, "properties": None}]},
        ]
        for bad in bad_payloads:
            with self.subTest(payload=repr(bad)[:60]):
                geocode.reset_providers()
                self.mock_providers(geosearch=bad, photon=payload(feature("Astoria Park")))
                report = {}
                results = geocode.quick_search("astoria", report=report)
                self.assertEqual([p["name"] for p in results], ["Astoria Park"],
                                 "healthy provider's answers must survive")
                self.assertEqual(report["geosearch"], "error")
        # And the mirror image: malformed Photon, healthy GeoSearch.
        geocode.reset_providers()
        self.mock_providers(geosearch=payload(feature("Astoria")), photon={"features": [None]})
        report = {}
        results = geocode.quick_search("astoria", report=report)
        self.assertEqual([p["name"] for p in results], ["Astoria"])
        self.assertEqual(report["photon"], "error")

    def test_breaker_pauses_after_two_failures_and_success_resets_it(self):
        geosearch = Mock(side_effect=[OSError("down"), OSError("down"),  # attempt + retry
                                      OSError("down"), OSError("down"),
                                      payload(feature("Astoria"))])
        with patch.object(geocode, "fetch_geosearch", geosearch), \
                patch.object(geocode, "fetch", Mock(return_value=EMPTY)):
            for query in ("one", "two"):
                report = {}
                geocode.quick_search(query, report=report)
                self.assertEqual(report["geosearch"], "error")
            calls = geosearch.call_count
            report = {}
            geocode.quick_search("three", report=report)
            self.assertEqual(report["geosearch"], "paused")
            self.assertEqual(geosearch.call_count, calls, "paused provider must not be asked")

    def test_success_between_failures_keeps_the_breaker_closed(self):
        geosearch = Mock(side_effect=[OSError("down"), OSError("down"),
                                      payload(feature("Astoria")),
                                      OSError("down"), OSError("down"),
                                      payload(feature("Astoria"))])
        with patch.object(geocode, "fetch_geosearch", geosearch), \
                patch.object(geocode, "fetch", Mock(return_value=EMPTY)):
            for query in ("one", "two", "three", "four"):
                report = {}
                geocode.quick_search(query, report=report)
                self.assertNotEqual(report["geosearch"], "paused", query)


class SearchCacheAndFullTests(ProviderTestCase):
    def test_empty_answer_is_cached_briefly(self):
        mocks = self.mock_providers(geosearch=EMPTY, photon=EMPTY)
        self.assertEqual(geocode.search("astoria"), [])
        counts = (mocks["geosearch"].call_count, mocks["photon"].call_count)
        report = {}
        self.assertEqual(geocode.search("astoria", report=report), [])
        self.assertEqual(report.get("cache"), "hit")
        self.assertEqual((mocks["geosearch"].call_count, mocks["photon"].call_count), counts)

    def test_full_search_429_is_not_retried_and_then_paused(self):
        mocks = self.mock_providers(full=http_error(429))
        with self.assertRaises(OSError):
            geocode.search("astoria", full=True)
        self.assertEqual(mocks["full"].call_count, 1, "a 429 must not be retried")
        report = {}
        with self.assertRaises(OSError):
            geocode.search("astoria park", full=True, report=report)
        self.assertEqual(report["nominatim"], "paused")
        self.assertEqual(mocks["full"].call_count, 1, "paused Nominatim must not be asked")

    def test_full_search_malformed_rows_are_a_provider_error(self):
        for rows in ({"a": 1}, [{"name": "X", "lat": "x", "lon": "y"}], [None], "nope"):
            with self.subTest(rows=repr(rows)[:40]):
                geocode.reset_providers()
                self.mock_providers(full=rows)
                with self.assertRaises(OSError):
                    geocode.search("astoria", full=True)


class GeocodeApiOutageTests(ProviderTestCase):
    def test_all_providers_timing_out_is_503_timeout_with_retry_after(self):
        self.mock_providers(geosearch=TimeoutError("slow"), photon=TimeoutError("slow"),
                            full=TimeoutError("slow"))
        response, body = self.api("astoria")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(body["status"], "timeout")
        self.assertEqual(body["results"], [])
        self.assertEqual(response["Retry-After"], "10")

    def test_all_providers_erroring_is_503_outage(self):
        self.mock_providers(geosearch=http_error(500), photon=OSError("down"),
                            full=OSError("down"))
        response, body = self.api("astoria")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(body["status"], "outage")
        self.assertEqual(body["results"], [])

    def test_clean_empty_is_no_match_not_degraded(self):
        mocks = self.mock_providers(geosearch=EMPTY, photon=EMPTY, full=[nominatim_row()])
        response, body = self.api("astoria")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["status"], "no_match")
        self.assertNotIn("degraded", body)
        self.assertEqual(mocks["full"].call_count, 0)

    def test_empty_with_one_provider_down_is_no_match_partial(self):
        self.mock_providers(geosearch=EMPTY, photon=OSError("down"))
        response, body = self.api("astoria")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["status"], "no_match_partial")
        self.assertEqual(body["degraded"], ["photon"])
        self.assertIn("private", response["Cache-Control"])

    def test_results_with_one_provider_down_are_ok_but_degraded(self):
        self.mock_providers(geosearch=http_error(429), photon=payload(feature("Astoria Park")))
        response, body = self.api("astoria")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["degraded"], ["geosearch"])
        self.assertEqual([p["name"] for p in body["results"]], ["Astoria Park"])
        self.assertIn("private", response["Cache-Control"])

    def test_repeat_search_keeps_the_degraded_warning(self):
        # Codex on #313: the second identical search hit the cache and came
        # back healthy, public-cached, and auto-pickable on Enter.
        mocks = self.mock_providers(geosearch=TimeoutError("slow"),
                                    photon=payload(feature("Astoria Park")))
        for _ in range(2):  # no cache clear between the calls
            response, body = self.api("astoria park")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(body["degraded"], ["geosearch"])
            self.assertEqual([p["name"] for p in body["results"]], ["Astoria Park"])
            self.assertIn("private", response["Cache-Control"])
        self.assertEqual(mocks["photon"].call_count, 1, "the repeat is a cache hit")

    def test_repeat_empty_partial_stays_no_match_partial(self):
        self.mock_providers(geosearch=EMPTY, photon=OSError("down"))
        for _ in range(2):
            response, body = self.api("astoria")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(body["status"], "no_match_partial")
            self.assertEqual(body["degraded"], ["photon"])
            self.assertIn("private", response["Cache-Control"])

    def test_degraded_answer_is_retried_after_the_short_ttl(self):
        self.mock_providers(geosearch=TimeoutError("slow"),
                            photon=payload(feature("Astoria Park")))
        _, body = self.api("astoria park")
        self.assertEqual(body["degraded"], ["geosearch"])
        # Age the cached partial answer past the short degraded TTL, then
        # both providers answer: the next search is healthy again.
        for key, (saved_at, results, states) in list(geocode._answers.items()):
            geocode._answers[key] = (saved_at - geocode.EMPTY_CACHE_SECONDS - 1, results, states)
        self.mock_providers(geosearch=payload(feature("Astoria Park")),
                            photon=payload(feature("Astoria Park")))
        response, body = self.api("astoria park")
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("degraded", body)
        self.assertIn("public", response["Cache-Control"])

    def test_malformed_payloads_never_make_the_api_500(self):
        self.mock_providers(geosearch=[], photon={"features": [None]}, full={"a": 1})
        response, body = self.api("astoria")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(body["results"], [])

    def test_full_search_empty_is_no_match_and_timeout_is_503(self):
        self.mock_providers(full=[])
        response, body = self.api("astoria", full="1")
        self.assertEqual((response.status_code, body["status"]), (200, "no_match"))
        geocode.reset_providers()
        self.mock_providers(full=TimeoutError("slow"))
        response, body = self.api("astoria", full="1")
        self.assertEqual((response.status_code, body["status"]), (503, "timeout"))

    def test_own_rate_limit_is_429_and_asks_no_provider(self):
        mocks = self.mock_providers(geosearch=EMPTY, photon=EMPTY, full=[])
        with patch.object(geocode, "_over_limit", return_value=True):
            response, body = self.api("astoria")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(body["results"], [])
        for mock in mocks.values():
            self.assertEqual(mock.call_count, 0)

    def test_short_query_asks_no_provider(self):
        mocks = self.mock_providers(geosearch=EMPTY, photon=EMPTY, full=[])
        response, body = self.api("ab")
        self.assertEqual((response.status_code, body), (200, {"results": []}))
        for mock in mocks.values():
            self.assertEqual(mock.call_count, 0)


class PlacesApiOutageTests(ProviderTestCase):
    def mock_places(self, geosearch=None, photon=None, overpass=None):
        mocks = {}
        for name, seam, value in (("geosearch", "fetch_geosearch_reverse", geosearch),
                                  ("photon", "fetch_photon_reverse", photon),
                                  ("overpass", "fetch_overpass", overpass)):
            mock = Mock(side_effect=value) if isinstance(value, BaseException) or callable(value) \
                else Mock(return_value=value)
            patcher = patch.object(places_api, seam, mock)
            patcher.start()
            self.addCleanup(patcher.stop)
            mocks[name] = mock
        return mocks

    def reverse_api(self):
        request = self.factory.get("/api/reverse/", {"lat": ASTORIA[0], "lon": ASTORIA[1]})
        response = places_api.reverse_api(request)
        return response, json.loads(response.content)

    def nearby_api(self):
        request = self.factory.get("/api/nearby/",
                                   {"lat": ASTORIA[0], "lon": ASTORIA[1], "kind": "cafe"})
        response = places_api.nearby_api(request)
        return response, json.loads(response.content)

    def test_reverse_falls_back_to_photon_on_geosearch_429(self):
        self.mock_places(geosearch=http_error(429), photon=payload(feature("Astoria Park")))
        response, body = self.reverse_api()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["place"]["name"], "Astoria Park")

    def test_reverse_both_down_is_503_and_both_empty_is_null_place(self):
        self.mock_places(geosearch=http_error(429), photon=OSError("down"))
        response, body = self.reverse_api()
        self.assertEqual((response.status_code, body["place"]), (503, None))
        places_api._answers.clear()
        mocks = self.mock_places(geosearch=EMPTY, photon=EMPTY)
        response, body = self.reverse_api()
        self.assertEqual((response.status_code, body["place"]), (200, None))
        # Pinned, not endorsed: an empty reverse answer is cached (7 days today),
        # so a struggling provider returning empty is remembered for a week.
        # Flagged for the reviewer in the PR; changing the TTL is out of R19 scope.
        counts = (mocks["geosearch"].call_count, mocks["photon"].call_count)
        self.reverse_api()
        self.assertEqual((mocks["geosearch"].call_count, mocks["photon"].call_count), counts)

    def test_reverse_malformed_shapes_are_503_or_fallback_never_500(self):
        self.mock_places(geosearch=[], photon=payload(feature("Astoria Park")))
        response, body = self.reverse_api()
        self.assertEqual((response.status_code, body["place"]["name"]), (200, "Astoria Park"))
        places_api._answers.clear()
        self.mock_places(geosearch={"features": [None]},
                         photon={"features": [{"geometry": None, "properties": {}}]})
        response, body = self.reverse_api()
        self.assertEqual((response.status_code, body["place"]), (503, None))

    def test_reverse_far_hit_is_rejected_and_falls_through(self):
        far = feature("Far Away", lat=ASTORIA[0] + 0.02, lon=ASTORIA[1])  # ~2.2 km away
        self.mock_places(geosearch=payload(far), photon=payload(feature("Astoria Park")))
        response, body = self.reverse_api()
        self.assertEqual(body["place"]["name"], "Astoria Park")
        places_api._answers.clear()
        self.mock_places(geosearch=payload(far), photon=payload(far))
        response, body = self.reverse_api()
        self.assertEqual((response.status_code, body["place"]), (200, None))

    def test_nearby_outage_timeout_and_malformed_are_503_empty_is_200(self):
        for overpass in (http_error(429), TimeoutError("slow"), [], {"elements": {"a": 1}},
                         {"elements": [{"center": None, "tags": {"name": "Cafe"}}]},
                         {"elements": [{"lat": "x", "lon": ASTORIA[1], "tags": {"name": "Cafe"}}]}):
            with self.subTest(overpass=repr(overpass)[:50]):
                places_api._answers.clear()
                self.mock_places(overpass=overpass)
                response, body = self.nearby_api()
                self.assertEqual((response.status_code, body["places"]), (503, []))
        places_api._answers.clear()
        mocks = self.mock_places(overpass={"elements": []})
        response, body = self.nearby_api()
        self.assertEqual((response.status_code, body["places"]), (200, []))
        self.nearby_api()  # empty nearby answers are cached for an hour
        self.assertEqual(mocks["overpass"].call_count, 1)

    def test_nearby_success_still_works(self):
        element = {"lat": ASTORIA[0] + 0.001, "lon": ASTORIA[1], "tags": {"name": "Near Cafe"}}
        self.mock_places(overpass={"elements": [element]})
        response, body = self.nearby_api()
        self.assertEqual(response.status_code, 200)
        self.assertEqual([p["name"] for p in body["places"]], ["Near Cafe"])

    def test_own_rate_limits_are_429_and_ask_no_provider(self):
        mocks = self.mock_places(geosearch=EMPTY, photon=EMPTY, overpass={"elements": []})
        with patch.object(places_api, "_over_limit", return_value=True):
            self.assertEqual(self.reverse_api()[0].status_code, 429)
            self.assertEqual(self.nearby_api()[0].status_code, 429)
        for mock in mocks.values():
            self.assertEqual(mock.call_count, 0)
