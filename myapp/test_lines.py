"""Lines pages: planned-work calendar, line pages, service patterns and reliability analytics."""
import time
from datetime import datetime, timedelta, timezone as dt_timezone
from pathlib import Path
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from myapp import arrivals, lines, planned, reliability, timetable
from myapp.models import ServiceAlert, StatusSnapshot

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = planned.NEW_YORK


def ts(d):
    return int(d.timestamp())


def make_alert(alert_id, kind, header, routes, periods, stops=()):
    starts = [p[0] for p in periods]
    ends = [p[1] for p in periods]
    return ServiceAlert.objects.create(
        alert_id=alert_id, alert_type=kind, header=header, routes=",".join(routes),
        start_time=datetime.fromtimestamp(min(starts), tz=dt_timezone.utc),
        end_time=datetime.fromtimestamp(max(ends), tz=dt_timezone.utc) if all(ends) else None,
        periods=[list(p) for p in periods], stops=list(stops),
    )


class PlannedTests(TestCase):
    def setUp(self):
        self.now = timezone.now().astimezone(NY)
        self.sat = (self.now + timedelta(days=(5 - self.now.weekday()) % 7 + 7)).replace(hour=1, minute=0, second=0, microsecond=0)
        # Weekend A suspension in the Rockaways (Queens), on two weekends.
        make_alert("a1", "Planned - Part Suspended", "No [A] trains in the Rockaways", ["A"],
                   [(ts(self.sat), ts(self.sat + timedelta(hours=52))), (ts(self.sat + timedelta(days=7)), ts(self.sat + timedelta(days=7, hours=52)))],
                   stops=["H04", "H06"])
        # Overnight N skips in Manhattan.
        night = self.now.replace(hour=23, minute=30, second=0, microsecond=0) + timedelta(days=1)
        make_alert("n1", "Planned - Stops Skipped", "[N] skips 49 St", ["N"], [(ts(night), ts(night + timedelta(hours=6)))], stops=["R15"])
        # Delays right now, open-ended.
        make_alert("d1", "Delays", "[2] delays", ["2"], [(ts(self.now - timedelta(minutes=10)), None)])
        make_alert("s1", "Station Notice", "Entrance closed", ["4"], [(ts(self.now - timedelta(days=1)), ts(self.now + timedelta(days=30)))], stops=["629"])

    def test_kinds(self):
        self.assertEqual(planned.kind_of("Planned - Part Suspended"), "suspended")
        self.assertEqual(planned.kind_of("Planned - Stops Skipped"), "stops_skipped")
        self.assertEqual(planned.kind_of("Planned - Express to Local"), "reroute")
        self.assertEqual(planned.kind_of("Station Notice"), "station")
        self.assertEqual(planned.kind_of("Delays"), "delays")

    def test_occurrences_one_per_window_with_boroughs(self):
        start = self.now.replace(hour=0, minute=0)
        entries = planned.occurrences(start, start + timedelta(days=30), route="A")
        self.assertEqual(len(entries), 2)
        self.assertEqual(entries[0]["boroughs"], ["Queens"])
        self.assertTrue(entries[0]["weekend"])
        self.assertEqual({s["name"] for s in entries[0]["stations"]} >= {"Broad Channel"}, True)

    def test_filters(self):
        start = self.now.replace(hour=0, minute=0)
        end = start + timedelta(days=30)
        self.assertEqual({e["id"] for e in planned.occurrences(start, end, borough="Manhattan")}, {"n1", "s1"})
        self.assertEqual({e["id"] for e in planned.occurrences(start, end, kind="stops_skipped")}, {"n1"})
        self.assertNotIn("d1", {e["id"] for e in planned.occurrences(start, end, include_now=False)})
        n = next(e for e in planned.occurrences(start, end) if e["id"] == "n1")
        self.assertTrue(n["overnight"])
        d = next(e for e in planned.occurrences(start, end) if e["id"] == "d1")
        self.assertTrue(d["open_ended"])

    def test_statuses_at_a_future_time(self):
        during = self.sat + timedelta(hours=10)
        self.assertEqual(planned.statuses_at(during).get("A"), "Planned - Part Suspended")
        self.assertNotIn("A", planned.statuses_at(self.sat - timedelta(hours=2)))
        self.assertNotIn("4", planned.statuses_at(self.now))  # station notices don't change a line's service

    def test_todays_delays_dont_follow_a_trip_into_tomorrow(self):
        self.assertEqual(planned.statuses_at(self.now + timedelta(minutes=30)).get("2"), "Delays")
        self.assertNotIn("2", planned.statuses_at(self.now + timedelta(days=1)))
        tomorrow = self.now + timedelta(days=1)
        self.assertEqual(planned.affecting({"2"}, tomorrow, tomorrow + timedelta(minutes=20)), [])

    def test_trip_planner_uses_the_alerts_for_its_time(self):
        later = self.sat + timedelta(hours=10)
        self.assertEqual(planned.problems_for_trip(later, None, {})["A"], "Planned - Part Suspended")
        self.assertEqual(planned.problems_for_trip(None, None, {"X": 1}), {"X": 1})  # leaving now: current statuses

    def test_annotate_trip(self):
        dep = ts(self.sat + timedelta(hours=10))
        result = {"options": [{"legs": [{"kind": "ride", "route": "A", "depart": dep, "arrive": dep + 1200}], "minutes": 20}]}
        planned.annotate_trip(result)
        self.assertEqual([w["id"] for w in result["options"][0]["planned_work"]], ["a1"])

    def test_api(self):
        data = self.client.get("/api/planned/", {"from": self.now.date().isoformat(), "to": (self.now + timedelta(days=20)).date().isoformat(),
                                                 "route": "A", "planned_only": "1"}).json()
        self.assertEqual(data["count"], 2)
        busy = [d for d, v in data["days"].items() if v["count"]]
        self.assertGreaterEqual(len(busy), 4)  # two weekends, Sat-Mon each
        self.assertIn("Queens", data["boroughs"])
        bad = self.client.get("/api/planned/", {"from": "nonsense", "borough": "Atlantis", "kind": "x"}).json()
        self.assertEqual(len(bad["days"]), planned.DEFAULT_DAYS)

    def test_trip_api_plans_saturday_without_the_suspended_line(self):
        with mock.patch("myapp.views.refresh_if_stale", return_value=None):
            dep = ts(self.sat + timedelta(hours=10))
            with mock.patch("myapp.planner.plan_timed", return_value=None):
                data = self.client.get("/api/trip/", {"from": "209", "to": "143", "depart": dep}).json()  # Far Rockaway -> Inwood
        self.assertIn("planned_work", data["options"][0])


class LinePagesTests(TestCase):
    def test_pages(self):
        for url in ("/lines/", "/lines/A/", "/lines/planned/", "/lines/gs/"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertEqual(self.client.get("/lines/XYZ/").status_code, 404)

    @mock.patch("myapp.views.refresh_if_stale", return_value=None)
    @mock.patch("myapp.elevators.get_outages", return_value=([{"station": "Jay St-MetroTech", "lines": ["F", "A"], "type": "Elevator", "upcoming": False}], None))
    @mock.patch("myapp.arrivals.feed_data", side_effect=OSError("down"))
    def test_line_api(self, *_):
        with mock.patch("myapp.timetable.current", return_value=None):
            data = self.client.get("/api/lines/F/").json()
        self.assertEqual(data["route"], "F")
        self.assertEqual(data["status"]["status"], "Good Service")
        self.assertEqual(len(data["elevators"]), 1)
        self.assertIsNone(data["trains"])  # feeds down: unknown, not zero
        self.assertIsNone(data["patterns"])  # timetable not loaded yet
        self.assertTrue(any(s["step_free"] for s in data["line"]["stops"]))
        self.assertEqual(self.client.get("/api/lines/nope/").status_code, 404)


class ServicePatternTests(TestCase):
    """On the real 2017 timetable: express runs and their skipped stations."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def patterns(self, route):
        with mock.patch("myapp.timetable.current", return_value=self.table):
            return lines.service_patterns(route, today=datetime(2017, 7, 12).date())

    def test_q_runs_express_in_brooklyn(self):
        pats = [p for p in self.patterns("Q")["patterns"] if p["dir"] == "N"]
        express = [p for p in pats if p["express"]]
        self.assertTrue(express)
        self.assertGreater(express[0]["per_hour"].get("weekday:am_rush", 0), 5)

    def test_6_diamond_express(self):
        express = [p for p in self.patterns("6")["patterns"] if p["express"]]
        self.assertTrue(express)
        self.assertIn("Pelham Bay Park", express[0]["to"]["name"] + express[0]["from"]["name"])

    def test_f_is_local_and_waits_are_reasonable(self):
        data = self.patterns("F")
        self.assertFalse(any(p["express"] for p in data["patterns"] if p["trips"] > 100))
        wait = data["scheduled_wait_min"]["N"]["weekday:am_rush"]
        self.assertTrue(1 <= wait <= 6, wait)

    def test_branches_are_not_called_skips(self):
        for p in self.patterns("A")["patterns"]:
            names = {s["name"] for s in p["skipped"]}
            self.assertNotIn("Beach 25 St", names)  # Far Rockaway branch, not a skipped stop


class AnalyticsTests(TestCase):
    def snap(self, minutes_ago, headway=None, **statuses):
        data = dict(statuses)
        if headway:
            data[reliability.HEADWAY_KEY] = headway
        StatusSnapshot.objects.create(taken_at=self.now - timedelta(minutes=minutes_ago), statuses=data)

    def setUp(self):
        self.now = timezone.now()
        # 3 hours every 10 minutes: F has delays for 40 minutes, then a gap, then 20 minutes.
        for i in range(18):
            m = 180 - i * 10
            f = "Delays" if 4 <= i < 8 or 12 <= i < 14 else "Good Service"
            self.snap(m, headway={"F": 480, "A": 600}, F=f, A="Good Service")

    def test_episodes_and_durations(self):
        data = reliability.summary(days=1, now=self.now, route="F")
        f = data["lines"]["F"]
        self.assertTrue(data["enough"])
        self.assertEqual(f["disruptions"], 2)
        self.assertEqual(f["disruption_minutes_max"], 35)  # 4 checks 10 min apart: 30 min + the last check's 5
        self.assertEqual(len(data["episodes"]), 2)
        self.assertEqual(f["observed_wait_min"], 4.0)  # half of 8 minutes
        self.assertEqual(data["lines"]["A"]["disruptions"], 0)
        self.assertNotIn(reliability.HEADWAY_KEY, data["lines"])

    def test_series_has_gaps_not_guesses(self):
        data = reliability.summary(days=1, now=self.now, route="F", bucket="hour")
        self.assertTrue(all("line" in p for p in data["series"]))
        thin = [p for p in data["series"] if p["n"] < reliability.MIN_SERIES_SNAPSHOTS]
        self.assertTrue(all(p["network"] is None for p in thin))

    def test_not_enough_data(self):
        StatusSnapshot.objects.all().delete()
        self.snap(5, F="Delays")
        data = reliability.summary(days=7, now=self.now)
        self.assertFalse(data["enough"])
        self.assertIsNone(data["lines"]["F"]["observed_wait_min"])

    def test_long_gap_ends_an_episode(self):
        StatusSnapshot.objects.all().delete()
        self.snap(200, F="Delays")
        self.snap(100, F="Delays")  # 100 minutes later: we don't know what happened in between
        self.assertEqual(reliability.summary(days=1, now=self.now)["lines"]["F"]["disruptions"], 2)

    def test_observed_headways_from_cached_feeds(self):
        now = time.time()
        index = {"A41N": [(now + 120, "F", "F01"), (now + 600, "F", "F01"), (now + 1080, "F", "F01")]}
        with mock.patch.dict(arrivals._cache, {"nyct%2Fgtfs-bdfm": (now, {"index": index})}, clear=True):
            self.assertEqual(reliability._observed_headways(now), {"F": 480})
        with mock.patch.dict(arrivals._cache, {"nyct%2Fgtfs-bdfm": (now - 600, {"index": index})}, clear=True):
            self.assertEqual(reliability._observed_headways(now), {})  # stale feed: nothing

    def test_record_stores_headways(self):
        StatusSnapshot.objects.all().delete()
        reliability.record({"F": {"status": "Good Service"}}, headways={"F": 300})
        self.assertEqual(StatusSnapshot.objects.get().statuses[reliability.HEADWAY_KEY], {"F": 300})

    def test_api(self):
        data = self.client.get("/api/reliability/", {"days": 1, "route": "f", "bucket": "hour"}).json()
        self.assertEqual(data["route"], "F")
        self.assertIn("episodes", data)
        self.assertIn("network", data)
