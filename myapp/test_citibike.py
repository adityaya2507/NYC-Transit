"""IN-09: Citi Bike docks near a point from the GBFS feeds (network faked)."""
import time
from unittest import mock

from django.test import SimpleTestCase

from myapp import citibike

NOW = 1_800_000_000
INFO = {"data": {"stations": [
    {"station_id": "a", "name": "W 42 St & 8 Ave", "lat": 40.7575, "lon": -73.9905, "capacity": 39},
    {"station_id": "b", "name": "W 41 St & 8 Ave", "lat": 40.7566, "lon": -73.9903, "capacity": 31},
    {"station_id": "c", "name": "Far away", "lat": 40.70, "lon": -73.95, "capacity": 20},
    {"station_id": "d", "name": "Stale dock", "lat": 40.7580, "lon": -73.9910, "capacity": 20},
    {"station_id": "e", "name": "Closed dock", "lat": 40.7570, "lon": -73.9915, "capacity": 20},
]}}
STATUS = {"data": {"stations": [
    {"station_id": "a", "num_bikes_available": 5, "num_ebikes_available": 2, "num_docks_available": 30,
     "is_installed": 1, "is_renting": 1, "is_returning": 1, "last_reported": NOW - 60},
    {"station_id": "b", "num_bikes_available": 0, "num_docks_available": 31,
     "is_installed": 1, "is_renting": 0, "is_returning": 1, "last_reported": NOW - 30},
    {"station_id": "d", "num_bikes_available": 9, "num_ebikes_available": 1, "num_docks_available": 3,
     "is_installed": 1, "is_renting": 1, "is_returning": 1, "last_reported": NOW - citibike.STALE_SECONDS - 5},
    {"station_id": "e", "num_bikes_available": 4, "num_docks_available": 3, "is_installed": 0, "last_reported": NOW - 10},
]}}
TIMES_SQ = (40.7570, -73.9905)


def fake_get(info=INFO, status=STATUS):
    def get(url):
        if url.endswith("station_information.json"):
            return info
        if isinstance(status, Exception):
            raise status
        return status
    return get


class NearTests(SimpleTestCase):
    def setUp(self):
        citibike.reset()

    def test_nearest_first_with_live_counts(self):
        with mock.patch.object(citibike, "_get", fake_get()):
            result = citibike.near(TIMES_SQ, 600, now=NOW)
        ids = [s["id"] for s in result["stations"]]
        self.assertNotIn("c", ids)  # outside the radius
        self.assertEqual(result["stations"], sorted(result["stations"], key=lambda s: s["metres"]))
        a = next(s for s in result["stations"] if s["id"] == "a")
        self.assertEqual((a["known"], a["bikes"], a["ebikes"], a["classic"], a["docks"]), (True, 5, 2, 3, 30))
        self.assertTrue(result["ok"] and "Citi Bike" in result["attribution"])

    def test_not_renting_is_reported_and_missing_ebike_count_is_not_guessed(self):
        with mock.patch.object(citibike, "_get", fake_get()):
            b = next(s for s in citibike.near(TIMES_SQ, 600, now=NOW)["stations"] if s["id"] == "b")
        self.assertFalse(b["renting"])
        self.assertIsNone(b["ebikes"])
        self.assertIsNone(b["classic"])

    def test_stale_and_uninstalled_docks_show_no_counts(self):
        with mock.patch.object(citibike, "_get", fake_get()):
            docks = {s["id"]: s for s in citibike.near(TIMES_SQ, 600, now=NOW)["stations"]}
        self.assertEqual((docks["d"]["known"], docks["d"]["reason"]), (False, "stale"))
        self.assertNotIn("bikes", docks["d"])
        self.assertEqual((docks["e"]["known"], docks["e"]["reason"]), (False, "not_installed"))

    def report(self, last_reported):
        status = {"station_id": "a", "num_bikes_available": 5, "num_docks_available": 30,
                  "is_installed": 1, "is_renting": 1, "is_returning": 1, "last_reported": last_reported}
        return citibike.describe("a", INFO["data"]["stations"][0], status, NOW)

    def test_a_report_from_the_future_is_not_trusted(self):
        # Copilot's finding on #28 (#114): a dock whose clock runs an hour ahead looked freshly reported
        for ahead in (citibike.CLOCK_SKEW_SECONDS + 1, 3600):
            dock = self.report(NOW + ahead)
            self.assertEqual((dock["known"], dock["reason"], dock["ahead_seconds"]), (False, "stale", ahead))
            self.assertNotIn("bikes", dock)

    def test_small_clock_skew_is_accepted(self):
        dock = self.report(NOW + citibike.CLOCK_SKEW_SECONDS)
        self.assertTrue(dock["known"])
        self.assertEqual(dock["age_seconds"], 0)

    def test_a_timestamp_that_is_not_a_time_shows_no_counts(self):
        for junk in (float("nan"), float("inf"), True, "1766800000", None, 0, -5):
            dock = self.report(junk)
            self.assertEqual((dock["known"], dock["reason"]), (False, "stale"), junk)

    def test_status_feed_down_lists_docks_without_counts(self):
        with mock.patch.object(citibike, "_get", fake_get(status=OSError("timeout"))):
            result = citibike.near(TIMES_SQ, 600, now=NOW)
        self.assertFalse(result["ok"])
        self.assertTrue(result["stations"])
        self.assertTrue(all(not s["known"] for s in result["stations"]))

    def test_old_counts_are_dropped_once_stale_when_the_feed_stays_down(self):
        with mock.patch.object(citibike, "_get", fake_get()):
            citibike.near(TIMES_SQ, 600, now=NOW)
        citibike._cache["status_at"] = time.time() - citibike.STALE_SECONDS - 10
        with mock.patch.object(citibike, "_get", fake_get(status=OSError("down"))):
            result = citibike.near(TIMES_SQ, 600, now=NOW)
        self.assertTrue(all(not s["known"] for s in result["stations"]))


class ApiTests(SimpleTestCase):
    def setUp(self):
        citibike.reset()

    def test_api_answers_with_counts(self):
        with mock.patch.object(citibike, "_get", fake_get()), mock.patch("time.time", return_value=NOW):
            r = self.client.get("/api/citibike/", {"lat": TIMES_SQ[0], "lon": TIMES_SQ[1]})
        self.assertEqual(r.status_code, 200)
        self.assertIn("max-age", r["Cache-Control"])
        self.assertTrue(r.json()["stations"])

    def test_bad_or_outside_nyc_coordinates_are_refused(self):
        for params in ({}, {"lat": "x", "lon": "1"}, {"lat": 40.73, "lon": -74.5}, {"lat": "nan", "lon": "-73.9"}):
            self.assertEqual(self.client.get("/api/citibike/", params).status_code, 400, params)

    def test_station_list_unreachable_is_a_503_not_a_crash(self):
        def down(url):
            raise OSError("down")
        with mock.patch.object(citibike, "_get", down):
            r = self.client.get("/api/citibike/", {"lat": TIMES_SQ[0], "lon": TIMES_SQ[1]})
        self.assertEqual(r.status_code, 503)
        self.assertEqual(r.json()["stations"], [])


class MapViewTests(SimpleTestCase):
    """Review of #28 (Account 1): the map asks for every dock in its view, not just the nearest 10."""

    def setUp(self):
        citibike.reset()
        stations = [{"station_id": f"s{i}", "name": f"Dock {i}", "lat": 40.754 + i * 0.0005, "lon": -73.987, "capacity": 20}
                    for i in range(30)]  # 30 docks ~55 m apart in a line north of Times Sq
        self.info = {"data": {"stations": stations}}
        self.status = {"data": {"stations": [
            {"station_id": f"s{i}", "num_bikes_available": 3, "num_docks_available": 10, "is_installed": 1,
             "is_renting": 1, "is_returning": 1, "last_reported": NOW - 30} for i in range(30)]}}

    def get(self, **params):
        with mock.patch.object(citibike, "_get", fake_get(self.info, self.status)), mock.patch("time.time", return_value=NOW):
            return self.client.get("/api/citibike/", {"lat": 40.754, "lon": -73.987, "radius": 2000, **params}).json()["stations"]

    def test_the_map_gets_every_dock_in_range(self):
        docks = self.get(limit=citibike.MAP_MAX_RESULTS)
        self.assertEqual(len(docks), 30)
        self.assertGreater(max(d["metres"] for d in docks), 1500)

    def test_without_a_limit_it_is_still_the_nearest_ten(self):
        self.assertEqual(len(self.get()), citibike.MAX_RESULTS)

    def test_the_limit_is_capped(self):
        self.assertEqual(len(self.get(limit=10_000)), 30)
        self.assertEqual(len(self.get(limit="junk")), citibike.MAX_RESULTS)
