"""Line dashboards: route diagram layout, service columns (express / skip-stop), schedule matching,
departure boards, feed measurements, analytics, the MTA's official figures and the comparison API."""
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from myapp import lines, official, reliability, schedule, timetable
from myapp import transit as tr
from myapp.models import StatusSnapshot

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = lines.NEW_YORK
DAY = datetime(2017, 7, 12, 8, 0, tzinfo=NY)  # a Wednesday the 2017 timetable covers


class FixtureMixin:
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def setUp(self):
        lines._diagram_cache.clear()
        lines._pattern_cache.clear()
        patches = [
            mock.patch("myapp.timetable.current", return_value=self.table),
            mock.patch("django.utils.timezone.now", return_value=DAY),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)


class DiagramTests(FixtureMixin, TestCase):
    def test_every_line_draws(self):
        for route in lines.SUBWAY_ROUTES:
            d = lines.diagram(route)
            self.assertIsNotNone(d, route)
            ids = [r["id"] for r in d["rows"]]
            self.assertEqual(len(ids), len(set(ids)), f"{route}: a station appears twice")
            self.assertGreaterEqual(len(ids), 2, route)
            for b in d["branches"]:
                self.assertGreater(b["lane"], 0)
                self.assertLessEqual(b["first"], b["last"])

    def test_z_page_uses_the_j_trunk_and_both_lines(self):
        j, z = lines.diagram("J"), lines.diagram("Z")
        self.assertEqual([r["id"] for r in j["rows"]], [r["id"] for r in z["rows"]])
        self.assertEqual(j["group"], ["J", "Z"])
        self.assertEqual(z["branches"], [])
        self.assertEqual(j["rows"][0]["name"], "Jamaica Center-Parsons/Archer")  # north at the top
        self.assertEqual(j["rows"][-1]["name"], "Broad St")
        routes = {c["route"] for c in j["columns"]}
        self.assertEqual(routes, {"J", "Z"})
        z_col = next(c for c in j["columns"] if c["route"] == "Z")
        self.assertTrue(z_col["express"])  # the Z runs through stations the J stops at
        self.assertLess(len(z_col["stops"]), len(j["rows"]))

    def test_a_branches_get_their_own_lane(self):
        d = lines.diagram("A")
        towards = {b["toward"] for b in d["branches"]}
        self.assertTrue(any("Lefferts" in x for x in towards), towards)
        self.assertEqual(d["lane_count"], 2)
        lefferts = next(b for b in d["branches"] if "Lefferts" in b["toward"])
        self.assertIsNone(lefferts["join_south"])  # a terminal branch: open at the far end
        self.assertIsNotNone(lefferts["join_north"])

    def test_branch_at_the_north_end(self):
        d = lines.diagram("5")
        dyre = next(b for b in d["branches"] if b["join_north"] is None)
        self.assertEqual(dyre["last"] + 1, dyre["join_south"])  # open at the top, joining the trunk below

    def test_local_stops_fill_in_between_express_stops(self):
        d = lines.diagram("4")
        names = [r["name"] for r in d["rows"]]
        # The 4's track pattern is the express; late-night locals add the Lexington Av local stops.
        self.assertIn("28 St", names)
        local = next(c for c in d["columns"] if not c["express"] and len(c["stops"]) == len(d["rows"]))
        express = [c for c in d["columns"] if c["express"]]
        self.assertTrue(express)
        self.assertGreater(local["per_hour"]["N"].get("weekday:early", 0), 0)
        self.assertEqual(local["per_hour"]["N"].get("weekday:am_rush", 0), 0)

    def test_skip_stop_is_mutual(self):
        """J and Z each skip stations the other serves: both are skip-stop."""
        stops = ["A", "B", "C", "D", "E"]
        fake = {
            "J": {"patterns": [{"dir": "N", "stop_ids": ["A", "B", "D", "E"], "trips": 50, "per_hour": {"weekday:am_rush": 6}}]},
            "Z": {"patterns": [{"dir": "N", "stop_ids": ["A", "C", "D", "E"], "trips": 40, "per_hour": {"weekday:am_rush": 5}}]},
        }
        with mock.patch("myapp.lines.service_patterns", side_effect=lambda r: fake[r]), \
             mock.patch("myapp.transit.station_name", side_effect=lambda s: s):
            cols, more = lines._columns("J", stops)
        self.assertEqual(more, 0)
        self.assertTrue(all(c["skip_stop"] for c in cols))
        self.assertEqual([c["route"] for c in cols], ["J", "Z"])

    def test_api_has_diagram_and_live_parts(self):
        with mock.patch("myapp.views.refresh_if_stale", return_value=None), \
             mock.patch("myapp.elevators.get_outages", return_value=([], None)), \
             mock.patch("myapp.trains.all_trains", return_value={"trains": [], "feeds": {"x": {"ok": True, "age": 12}}}):
            data = self.client.get("/api/lines/j/").json()
            live = self.client.get("/api/lines/J/live/").json()
        self.assertEqual(data["group"], ["J", "Z"])
        self.assertIn("Queens", data["boroughs"])
        self.assertEqual(data["stations"], len(data["diagram"]["rows"]))
        self.assertEqual(data["trains"], [])
        self.assertEqual(data["live"]["feed_age"], 12)
        self.assertEqual(live["trains"], [])
        self.assertIn("now", live)
        self.assertEqual(self.client.get("/api/lines/XX/live/").status_code, 404)

    def test_trains_missing_when_feeds_down(self):
        with mock.patch("myapp.trains.all_trains", return_value={"trains": [], "feeds": {"x": {"ok": False}}}):
            trains, _ = lines.live_trains("J")
        self.assertIsNone(trains)


def _trip_from_table(table, route, direction, day, at_seconds):
    """A live-feed style trip built from a real timetable trip that's running at `at_seconds`."""
    services = timetable._active_services(table.services, day)
    midnight = timetable.midnight_epoch(day)
    by_id = {s["id"]: s for s in tr.catalog()["stations"]}
    for i in table.by_route[(route, direction)]:
        p = table.patterns[i]
        for sid in services:
            for start in p["trips"].get(sid, []):
                if start <= at_seconds <= start + p["offsets"][-1] - 300:
                    stops = [(by_id[s]["gtfs_stop_ids"][0] + direction, midnight + start + o, midnight + start + o) for s, o in zip(p["stops"], p["offsets"])]
                    return {"id": f"{start * 100 // 60:06d}_{route}..{direction}", "route": route, "dir": direction,
                            "origin": start, "date": day.strftime("%Y%m%d"), "stops": stops,
                            "last": by_id[p["stops"][-1]]["gtfs_stop_ids"][0]}, p, midnight + start
    return None, None, None


class ScheduleTests(FixtureMixin, TestCase):
    def test_match_and_delay(self):
        trip, p, start = _trip_from_table(self.table, "F", "N", DAY.date(), 8 * 3600)
        self.assertIsNotNone(trip)
        station = p["stops"][5]
        due = schedule.scheduled_at("F", "N", trip["origin"], trip["date"], station, self.table)
        self.assertEqual(due, start + p["offsets"][5])
        self.assertEqual(schedule.delay_seconds(due + 240, due), 240)
        self.assertEqual(schedule.label(240), "on_time")
        self.assertEqual(schedule.label(360), "late")
        self.assertEqual(schedule.label(-120), "early")
        self.assertIsNone(schedule.delay_seconds(due + 3 * 3600, due))  # implausible: not the same trip
        self.assertIsNone(schedule.scheduled_at("F", "N", trip["origin"] + 7, trip["date"], station, self.table))

    def test_departures_from_the_timetable(self):
        now = DAY.timestamp()
        deps = schedule.departures(["F"], "N", "167", now, 30 * 60, self.table)  # Jay St-MetroTech? any F stop
        if not deps:
            station = next(s for s in self.table.patterns[self.table.by_route[("F", "N")][0]]["stops"][3:4])
            deps = schedule.departures(["F"], "N", station, now, 30 * 60, self.table)
        self.assertTrue(deps)
        self.assertTrue(all(now <= d["at"] <= now + 30 * 60 for d in deps))
        self.assertEqual(deps, sorted(deps, key=lambda d: d["at"]))


class BoardTests(FixtureMixin, TestCase):
    def test_live_rows_are_matched_then_scheduled_rows_follow(self):
        now = DAY.timestamp()
        trip, p, _ = _trip_from_table(self.table, "F", "N", DAY.date(), 8 * 3600)
        station = next(s for s, (_g, _d, arr) in zip(p["stops"], trip["stops"]) if arr > now + 120)
        idx = p["stops"].index(station)
        # Make the train 6 minutes late everywhere ahead.
        late = dict(trip, stops=[(g, d + 360, a + 360) for g, d, a in trip["stops"]])
        feed = {"trips": [late], "vehicles": {}, "timestamp": int(now) - 20, "index": {}}
        with mock.patch("myapp.arrivals.feed_data", return_value=feed):
            data = lines.board("F", station, now=now)
        rows = data["departures"]["N"]
        live = [r for r in rows if r["source"] == "live"]
        self.assertEqual(len(live), 1)
        self.assertEqual(live[0]["delay"], 360)
        self.assertEqual(live[0]["punctuality"], "late")
        self.assertEqual(live[0]["scheduled"], live[0]["at"] - 360)
        self.assertTrue(all(r["at"] > live[0]["at"] for r in rows if r["source"] == "scheduled"))
        self.assertTrue(data["live"])
        self.assertEqual(data["feed_age"], 20)
        self.assertGreaterEqual(idx, 0)

    def test_no_live_data_falls_back_to_the_timetable(self):
        trip, p, _ = _trip_from_table(self.table, "F", "N", DAY.date(), 8 * 3600)
        with mock.patch("myapp.arrivals.feed_data", side_effect=OSError("down")):
            data = lines.board("F", p["stops"][3], now=DAY.timestamp())
        self.assertFalse(data["live"])
        self.assertTrue(data["departures"]["N"])
        self.assertTrue(all(r["source"] == "scheduled" for r in data["departures"]["N"]))

    def test_api(self):
        with mock.patch("myapp.arrivals.feed_data", side_effect=OSError("down")), \
             mock.patch("myapp.views.refresh_if_stale", return_value=None):
            ok = self.client.get("/api/lines/F/board/", {"station": "167"})
            self.assertEqual(self.client.get("/api/lines/F/board/", {"station": "nope"}).status_code, 404)
        self.assertEqual(ok.status_code, 200)
        self.assertIn("alerts", ok.json())


class MeasureTests(FixtureMixin, TestCase):
    def test_headways_trains_and_delays_from_feeds(self):
        now = DAY.timestamp()
        trip, _, _ = _trip_from_table(self.table, "F", "N", DAY.date(), 8 * 3600)
        late = dict(trip, stops=[(g, d + 420, a + 420) for g, d, a in trip["stops"]])
        on_time = dict(trip, id="x2")
        feed = {"trips": [late, on_time], "index": {"F20N": [(now + 60, "F", "F27"), (now + 420, "F", "F27"), (now + 780, "F", "F27")]}}
        headways, trains, delays = reliability.measure(now, feeds={"nyct%2Fgtfs-bdfm": feed}, table=self.table)
        self.assertEqual(headways["F"], 360)
        self.assertEqual(trains["F"], 2)
        median, late_share, n = delays["F"]
        self.assertEqual(n, 2)
        self.assertEqual(late_share, 0.5)
        self.assertEqual(median, 210)


class AnalyticsDetailTests(TestCase):
    def setUp(self):
        self.now = timezone.now()
        # Two days of checks every 10 min; the A has delays every weekday morning at 8.
        t = self.now - timedelta(days=2)
        while t < self.now:
            local = t.astimezone(NY)
            bad = local.weekday() < 5 and local.hour == 8
            StatusSnapshot.objects.create(taken_at=t, statuses={
                "A": "Delays" if bad else "Good Service", "F": "Good Service",
                reliability.HEADWAY_KEY: {"A": 480}, reliability.TRAINS_KEY: {"A": 30},
                reliability.DELAY_KEY: {"A": [120, 0.2, 10]},
            })
            t += timedelta(minutes=10)
        reliability._cache.clear()

    def test_meta_keys_are_not_lines(self):
        data = reliability.summary(days=7, now=self.now)
        self.assertEqual(set(data["lines"]), {"A", "F"})
        self.assertEqual(data["lines"]["A"]["late_share"], 0.2)
        self.assertEqual(data["lines"]["A"]["delay_median_min"], 2.0)

    def test_heatmap_and_segments(self):
        a = reliability.analytics("A", days=7, now=self.now)
        cells = {(c["day"], c["hour"]): c for c in a["heatmap"]}
        self.assertEqual(len(a["heatmap"]), 7 * 24)
        busy = [c for c in a["heatmap"] if c["share"] is not None]
        self.assertTrue(busy)
        for c in a["heatmap"]:
            if c["n"] < reliability.MIN_CELL_SNAPSHOTS:
                self.assertIsNone(c["share"])  # never a number from too few checks
        eight = [c for (d, h), c in cells.items() if h == 8 and d < 5 and c["share"] is not None]
        if eight:
            self.assertEqual(eight[0]["share"], 1.0)
        seg = a["segments"]
        for name in ("peak", "offpeak", "weekend"):
            if seg[name]["n"] < reliability.MIN_SEGMENT_SNAPSHOTS:
                self.assertIsNone(seg[name]["problem_share"])
        self.assertTrue(all(e["status"] == "Delays" for e in a["timeline"]))

    def test_analytics_api(self):
        with mock.patch("myapp.official.current", return_value=None):
            data = self.client.get("/api/lines/A/analytics/", {"days": 7}).json()
        self.assertEqual(data["days"], 7)
        self.assertIn("heatmap", data["detail"])
        self.assertFalse(data["official"]["available"])
        self.assertEqual(self.client.get("/api/lines/A/analytics/", {"days": 13}).json()["days"], 30)  # unknown period: default


JOURNEY = [
    {"month": "2026-09-01T00:00:00.000", "line": "JZ", "period": "peak", "num_passengers": "100", "additional_platform_time": "1.2",
     "additional_train_time": "0.5", "over_five_mins_perc": "0.2", "customer_journey_time": "0.80"},
    {"month": "2026-10-01T00:00:00.000", "line": "JZ", "period": "peak", "num_passengers": "100", "additional_platform_time": "1.0",
     "additional_train_time": "0.5", "over_five_mins_perc": "0.15", "customer_journey_time": "0.85"},
    {"month": "2026-10-01T00:00:00.000", "line": "A", "period": "peak", "num_passengers": "300", "additional_platform_time": "2.0",
     "additional_train_time": "0.9", "over_five_mins_perc": "0.3", "customer_journey_time": "0.65"},
]
WAIT = [
    {"month": "2026-10-01T00:00:00.000", "line": "J", "day_type": "1", "period": "peak", "num_timepoints_passing_wait_assessment": "80",
     "num_sched_timepoints": "100", "wait_assessment": "0.8"},
    {"month": "2026-10-01T00:00:00.000", "line": "J", "day_type": "2", "period": "offpeak", "num_timepoints_passing_wait_assessment": "45",
     "num_sched_timepoints": "50", "wait_assessment": "0.9"},
]


class OfficialTests(TestCase):
    def setUp(self):
        self.data = official.parse(JOURNEY, WAIT)

    def test_parse_and_names(self):
        self.assertEqual(self.data["months"], ["2026-09", "2026-10"])
        z = official.for_route("Z", self.data)
        self.assertTrue(z["available"])
        self.assertEqual(z["line_label"], {"journey": "JZ", "wait": "J"})
        self.assertEqual(z["shared_with"], ["J"])
        self.assertEqual(len(z["journey"]), 2)
        self.assertEqual(z["wait"][1]["day_type"], "weekend")

    def test_network_is_passenger_weighted(self):
        net = official.for_route("J", self.data)["network"]["journey"]
        oct_peak = next(r for r in net if r["month"] == "2026-10")
        self.assertAlmostEqual(oct_peak["cjtp"], (0.85 * 100 + 0.65 * 300) / 400, places=4)

    def test_latest_averages(self):
        j = official.latest("J", self.data)
        self.assertAlmostEqual(j["cjtp"], 0.825, places=3)
        self.assertAlmostEqual(j["wa"], 125 / 150, places=4)
        self.assertIsNone(official.latest("SI", self.data))
        self.assertFalse(official.for_route("SI", self.data)["available"])

    def test_no_data_yet_is_not_an_error(self):
        with mock.patch.dict(official._state, {"data": None, "loaded_at": 0.0, "loading": False}), \
             mock.patch("myapp.official._load_file", return_value=(None, 0.0)):
            out = official.for_route("A", None)
        self.assertFalse(out["available"])


class CompareTests(FixtureMixin, TestCase):
    def test_api(self):
        with mock.patch("myapp.official.current", return_value=official.parse(JOURNEY, WAIT)):
            data = self.client.get("/api/lines/compare/", {"routes": "J,A,nope"}).json()
        self.assertEqual(set(data["lines"]), {"J", "A"})
        a = data["lines"]["A"]
        self.assertEqual(a["official"]["cjtp"], 0.65)
        self.assertGreater(a["stations"], 30)
        self.assertGreaterEqual(a["stations"], a["step_free"])
        self.assertGreater(a["scheduled_per_hour"], 0)

    def test_pages(self):
        self.assertEqual(self.client.get("/lines/compare/").status_code, 200)
        self.assertContains(self.client.get("/lines/J/"), "line-page.js")
