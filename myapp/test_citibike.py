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


class OutageTests(SimpleTestCase):
    """Account 3's review of #28: an outage must not tie up the site, one bad record must not hide every
    dock, and the raw error never reaches the page."""

    def setUp(self):
        citibike.reset()

    def counting(self, status):
        calls = {"info": 0, "status": 0}
        inner = fake_get(status=status)

        def get(url):
            calls["info" if url.endswith("station_information.json") else "status"] += 1
            return inner(url)
        return get, calls

    def test_a_failed_status_fetch_is_not_retried_for_a_minute(self):
        get, calls = self.counting(OSError("timed out"))
        with mock.patch.object(citibike, "_get", get):
            for _ in range(10):
                citibike.near(TIMES_SQ, 600, now=NOW)
            self.assertEqual(calls["status"], 1)
            citibike._cache["status_failed_at"] -= citibike.RETRY_AFTER_FAILURE_SECONDS + 1
            citibike.near(TIMES_SQ, 600, now=NOW)
        self.assertEqual(calls["status"], 2)

    def test_a_failed_station_list_is_not_retried_for_a_minute(self):
        calls = []

        def down(url):
            calls.append(url)
            raise OSError("down")
        with mock.patch.object(citibike, "_get", down):
            for _ in range(10):
                r = self.client.get("/api/citibike/", {"lat": TIMES_SQ[0], "lon": TIMES_SQ[1]})
                self.assertEqual(r.status_code, 503)
        self.assertEqual(len(calls), 1)

    def test_only_one_request_fetches_status_at_a_time(self):
        import threading
        started, release, calls = threading.Event(), threading.Event(), []

        def slow(url):
            if url.endswith("station_information.json"):
                return INFO
            calls.append(url)
            started.set()
            release.wait(5)
            return STATUS
        with mock.patch.object(citibike, "_get", slow):
            citibike._stations()
            first = threading.Thread(target=citibike.near, args=(TIMES_SQ, 600), kwargs={"now": NOW})
            first.start()
            self.assertTrue(started.wait(5))
            t0 = time.monotonic()
            others = [citibike.near(TIMES_SQ, 600, now=NOW) for _ in range(5)]  # while the first is still waiting
            self.assertLess(time.monotonic() - t0, 1)
            release.set()
            first.join(5)
        self.assertEqual(len(calls), 1)
        self.assertTrue(all(not s["known"] for o in others for s in o["stations"]))  # no counts yet, none guessed

    def test_one_bad_record_hides_only_that_dock(self):
        status = {"data": {"stations": [dict(STATUS["data"]["stations"][0], num_bikes_available="lots"),
                                        STATUS["data"]["stations"][1]]}}
        with mock.patch.object(citibike, "_get", fake_get(status=status)):
            docks = {s["id"]: s for s in citibike.near(TIMES_SQ, 600, now=NOW)["stations"]}
        self.assertEqual((docks["a"]["known"], docks["a"]["reason"]), (False, "no_status"))
        self.assertNotIn("bikes", docks["a"])
        self.assertTrue(docks["b"]["known"])

    def test_the_raw_error_never_reaches_the_answer(self):
        with mock.patch.object(citibike, "_get", fake_get(status=OSError("timed out at 10.0.0.7:443"))), \
                mock.patch("time.time", return_value=NOW):
            body = self.client.get("/api/citibike/", {"lat": TIMES_SQ[0], "lon": TIMES_SQ[1]}).json()
        self.assertEqual(body["error"], citibike.PUBLIC_ERROR)
        self.assertNotIn("10.0.0.7", str(body))
        self.assertEqual(citibike.status()["error"], citibike.PUBLIC_ERROR)

    def test_a_station_without_an_id_hides_only_itself(self):
        info = {"data": {"stations": [{"name": "No id", "lat": 40.7571, "lon": -73.9906}, "not a record",
                                      *INFO["data"]["stations"]]}}
        with mock.patch.object(citibike, "_get", fake_get(info=info)):
            docks = {s["id"] for s in citibike.near(TIMES_SQ, 600, now=NOW)["stations"]}
        self.assertIn("a", docks)
        self.assertEqual(len(citibike._cache["info"]), len(INFO["data"]["stations"]))

    def test_an_empty_station_list_is_a_failed_fetch_not_an_empty_map(self):
        for info in ({"data": {"stations": []}}, {"data": {}}, {"data": {"stations": [{"station_id": "x"}]}}):
            citibike.reset()
            with mock.patch.object(citibike, "_get", fake_get(info=info)):
                r = self.client.get("/api/citibike/", {"lat": TIMES_SQ[0], "lon": TIMES_SQ[1]})
            self.assertEqual(r.status_code, 503, info)
            self.assertIsNone(citibike._cache["info"])  # nothing kept for six hours
            self.assertGreater(citibike._cache["info_failed_at"], 0)

    def test_an_empty_list_keeps_the_last_good_one(self):
        with mock.patch.object(citibike, "_get", fake_get()):
            citibike._stations()
        citibike._cache["info_at"] -= citibike.INFO_CACHE_SECONDS + 1
        with mock.patch.object(citibike, "_get", fake_get(info={"data": {"stations": []}})):
            self.assertEqual(len(citibike._stations()), len(INFO["data"]["stations"]))

    def test_a_negative_count_is_unknown_not_minus_three_bikes(self):
        for field in ("num_bikes_available", "num_docks_available", "num_ebikes_available"):
            citibike.reset()
            status = {"data": {"stations": [dict(STATUS["data"]["stations"][0], **{field: -3}),
                                            STATUS["data"]["stations"][1]]}}
            with mock.patch.object(citibike, "_get", fake_get(status=status)):
                docks = {s["id"]: s for s in citibike.near(TIMES_SQ, 600, now=NOW)["stations"]}
            self.assertEqual((docks["a"]["known"], docks["a"]["reason"]), (False, "no_status"), field)
            self.assertTrue(docks["b"]["known"])


class EmptyStatusTests(SimpleTestCase):
    """Codex's re-review of #28 at 66c7945: a status feed with no usable station is a failed fetch. It keeps the
    last counts with their original time (so they still go stale on schedule) and pauses retries."""

    EMPTY = ({"data": {"stations": []}}, {}, {"data": {"stations": [{}]}}, {"data": {"stations": ["x", None]}},
             # no usable id: blank, whitespace or not a scalar (Codex, #28 re-review at 4300088)
             {"data": {"stations": [{"station_id": ""}]}}, {"data": {"stations": [{"station_id": "  "}]}},
             {"data": {"stations": [{"station_id": []}]}}, {"data": {"stations": [{"station_id": {"id": "a"}}]}},
             {"data": {"stations": [{"station_id": True}, {"station_id": 1.5}]}})

    def setUp(self):
        citibike.reset()

    def test_warm_an_empty_refresh_keeps_the_last_counts_and_their_age(self):
        for empty in self.EMPTY:
            citibike.reset()
            with mock.patch.object(citibike, "_get", fake_get()), mock.patch("time.time", return_value=NOW):
                citibike._status()
            with mock.patch.object(citibike, "_get", fake_get(status=empty)), \
                    mock.patch("time.time", return_value=NOW + 61):
                statuses, error = citibike._status()
            self.assertEqual(len(statuses), len(STATUS["data"]["stations"]), empty)
            self.assertEqual(citibike._cache["status_at"], NOW, empty)  # not made to look fresh
            self.assertEqual(error, citibike.PUBLIC_ERROR, empty)
            self.assertEqual(citibike._cache["status_failed_at"], NOW + 61, empty)

    def test_cold_an_empty_feed_is_reported_as_down(self):
        for empty in self.EMPTY:
            citibike.reset()
            with mock.patch.object(citibike, "_get", fake_get(status=empty)):
                r = citibike.near(TIMES_SQ, 600, now=NOW)
            self.assertFalse(r["ok"], empty)
            self.assertEqual(r["error"], citibike.PUBLIC_ERROR)
            self.assertTrue(all(not s["known"] for s in r["stations"]))
            self.assertIsNone(citibike._cache["status"])

    def test_an_empty_refresh_is_not_retried_for_a_minute(self):
        calls = []

        def get(url):
            calls.append(url)
            return fake_get(status={"data": {"stations": []}})(url)
        with mock.patch.object(citibike, "_get", get), mock.patch("time.time", return_value=NOW):
            for _ in range(5):
                citibike._status()
        self.assertEqual(sum(u.endswith("station_status.json") for u in calls), 1)

    def test_kept_counts_still_go_stale_on_their_original_time(self):
        with mock.patch.object(citibike, "_get", fake_get()), mock.patch("time.time", return_value=NOW):
            citibike._status()
        later = NOW + citibike.STALE_SECONDS + 1
        with mock.patch.object(citibike, "_get", fake_get(status={"data": {"stations": []}})), \
                mock.patch("time.time", return_value=later):
            statuses, error = citibike._status()
        self.assertEqual(statuses, {})
        self.assertEqual(error, citibike.PUBLIC_ERROR)

    def test_a_feed_with_zero_bikes_everywhere_is_valid(self):
        status = {"data": {"stations": [dict(s, num_bikes_available=0, num_ebikes_available=0)
                                        for s in STATUS["data"]["stations"]]}}
        with mock.patch.object(citibike, "_get", fake_get(status=status)):
            r = citibike.near(TIMES_SQ, 600, now=NOW)
        self.assertTrue(r["ok"])
        docks = {s["id"]: s for s in r["stations"]}
        self.assertEqual((docks["a"]["known"], docks["a"]["bikes"]), (True, 0))

    def test_a_mixed_list_keeps_the_valid_docks_including_zero_bikes(self):
        good = [dict(s, num_bikes_available=0, num_ebikes_available=0) for s in STATUS["data"]["stations"][:2]]
        status = {"data": {"stations": [{"station_id": "", "num_bikes_available": 7}, {"station_id": []},
                                        {"station_id": "   "}, *good]}}
        with mock.patch.object(citibike, "_get", fake_get(status=status)):
            r = citibike.near(TIMES_SQ, 600, now=NOW)
        self.assertTrue(r["ok"])
        self.assertEqual(set(citibike._cache["status"]), {"a", "b"})  # nothing kept under an unusable key
        docks = {s["id"]: s for s in r["stations"]}
        self.assertEqual((docks["a"]["known"], docks["a"]["bikes"]), (True, 0))

    def test_a_numeric_id_still_matches_its_dock(self):
        info = {"data": {"stations": [dict(INFO["data"]["stations"][0], station_id=72)]}}
        status = {"data": {"stations": [dict(STATUS["data"]["stations"][0], station_id=72)]}}
        with mock.patch.object(citibike, "_get", fake_get(info=info, status=status)):
            docks = {s["id"]: s for s in citibike.near(TIMES_SQ, 600, now=NOW)["stations"]}
        self.assertTrue(docks["72"]["known"])


class StationInfoIdTests(SimpleTestCase):
    def setUp(self):
        citibike.reset()

    def test_a_station_list_with_only_unusable_ids_is_a_failed_fetch(self):
        for sid in ("", "  ", [], {"x": 1}, True, None):
            citibike.reset()
            info = {"data": {"stations": [dict(INFO["data"]["stations"][0], station_id=sid)]}}
            with mock.patch.object(citibike, "_get", fake_get(info=info)):
                r = self.client.get("/api/citibike/", {"lat": TIMES_SQ[0], "lon": TIMES_SQ[1]})
            self.assertEqual(r.status_code, 503, sid)
            self.assertIsNone(citibike._cache["info"])


class NonFiniteCapacityTests(SimpleTestCase):
    """A capacity of NaN or ±Infinity (json.load accepts them) is unknown, so /api/citibike/ stays valid JSON
    and the other docks keep their counts (Account 3, #28 at 4a846f9)."""
    def setUp(self):
        citibike.reset()

    def test_a_non_finite_or_unusable_capacity_is_unknown_and_the_answer_is_valid_json(self):
        import json
        for bad in (float("nan"), float("inf"), float("-inf"), -5, 2.5, True, "39", [39]):
            citibike.reset()
            stations = [dict(s) for s in INFO["data"]["stations"]]
            stations[1]["capacity"] = bad  # dock "b"
            with mock.patch.object(citibike, "_get", fake_get(info={"data": {"stations": stations}})), \
                    mock.patch("time.time", return_value=NOW):
                r = self.client.get("/api/citibike/", {"lat": TIMES_SQ[0], "lon": TIMES_SQ[1]})
            self.assertEqual(r.status_code, 200, bad)
            body = json.loads(r.content, parse_constant=lambda c: self.fail(f"{c} in the answer for {bad!r}"))
            docks = {s["id"]: s for s in body["stations"]}
            self.assertIsNone(docks["b"]["capacity"], bad)
            self.assertEqual((docks["b"]["known"], docks["b"]["bikes"], docks["b"]["docks"]), (True, 0, 31), bad)
            self.assertEqual((docks["a"]["capacity"], docks["a"]["bikes"]), (39, 5), bad)
            self.assertEqual((docks["d"]["known"], docks["d"]["reason"]), (False, "stale"), bad)  # stale stays stale

    def test_a_whole_number_capacity_is_kept(self):
        for good, want in ((0, 0), (39, 39), (39.0, 39)):
            citibike.reset()
            stations = [dict(INFO["data"]["stations"][0], capacity=good)]
            with mock.patch.object(citibike, "_get", fake_get(info={"data": {"stations": stations}})):
                self.assertEqual(citibike._stations()["a"]["capacity"], want, good)

    def test_a_name_that_is_not_text_is_blank_not_nan(self):
        import json
        stations = [dict(INFO["data"]["stations"][0], name=float("nan"))]
        with mock.patch.object(citibike, "_get", fake_get(info={"data": {"stations": stations}})), \
                mock.patch("time.time", return_value=NOW):
            r = self.client.get("/api/citibike/", {"lat": TIMES_SQ[0], "lon": TIMES_SQ[1]})
        body = json.loads(r.content, parse_constant=lambda c: self.fail(f"{c} in the answer"))
        self.assertEqual(body["stations"][0]["name"], "")
