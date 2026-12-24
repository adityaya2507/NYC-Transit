"""IN-80: feed freshness and provider health in /api/health/."""
from datetime import date, timedelta
from types import SimpleNamespace
from unittest import mock

from django.test import TestCase
from django.utils import timezone

from . import buses, elevators, lirr, mnr, monitoring
from .models import ServiceAlert

TODAY = date(2026, 12, 23)


class FeedStateTests(TestCase):
    def test_feed_state_uses_the_planners_own_cut_off(self):
        limit = monitoring.LIVE_MAX_AGE_SECONDS
        self.assertEqual(monitoring.feed_state(0), "fresh")
        self.assertEqual(monitoring.feed_state(limit), "fresh")
        self.assertEqual(monitoring.feed_state(limit + 1), "stale")
        self.assertEqual(monitoring.feed_state(None), "down")

    def test_a_feed_stamped_in_the_future_is_stale_like_the_planner_says(self):
        skew = monitoring.LIVE_CLOCK_SKEW_SECONDS
        self.assertEqual(monitoring.feed_state(-skew), "fresh")
        self.assertEqual(monitoring.feed_state(-skew - 1), "stale")

    def test_provider_never_asked_is_unknown_not_down(self):
        self.assertEqual(monitoring.provider_state(None, 60), "unknown")
        self.assertEqual(monitoring.provider_state(61, 60), "stale")

    def test_elevator_cut_off_matches_step_free_trust(self):
        from .accessibility import STALE_OUTAGES_SECONDS
        self.assertEqual(monitoring.ELEVATORS_STALE_SECONDS, STALE_OUTAGES_SECONDS)


class ScheduleTests(TestCase):
    def test_last_service_day_counts_added_dates(self):
        services = {"a": {"end": "20270102", "add": []}, "b": {"end": "", "add": ["20270105"]}, "c": {"end": "20261231"}}
        self.assertEqual(monitoring.last_service_day(services), "20270105")
        self.assertIsNone(monitoring.last_service_day({}))
        self.assertIsNone(monitoring.last_service_day(None))

    def test_schedules_read_loaded_tables_only(self):
        bus = SimpleNamespace(last="20270102")
        rail = SimpleNamespace(services={"x": {"end": "20270228", "add": []}})
        with mock.patch.dict(buses._state, {"buses": bus}), mock.patch.dict(lirr._state, {"table": rail}), \
                mock.patch.object(mnr, "current", return_value=None):
            items = {s["schedule"]: s for s in monitoring.schedules(TODAY)}
        self.assertEqual(set(items), {"buses", "lirr"}, "Metro-North is left out when its data isn't built")
        self.assertEqual(items["buses"]["days_left"], 10)
        self.assertTrue(items["buses"]["expiring"])
        self.assertEqual(items["lirr"]["last_day"], "20270228")
        self.assertFalse(items["lirr"]["expiring"])

    def test_metro_north_is_loaded_like_its_health_status_so_cold_starts_agree(self):
        rail = SimpleNamespace(services={"x": {"end": "20270105", "add": []}})
        with mock.patch.dict(mnr._state, {"table": None}), mock.patch.object(mnr, "current", return_value=rail) as current:
            items = {s["schedule"]: s for s in monitoring.schedules(TODAY)}
        current.assert_called_once()
        self.assertTrue(items["mnr"]["expiring"], "an expiring Metro-North schedule is seen even if nothing asked for it yet")

    def test_an_unloaded_schedule_says_so(self):
        with mock.patch.dict(buses._state, {"buses": None}), mock.patch.dict(lirr._state, {"table": None}), \
                mock.patch.object(mnr, "current", return_value=None):
            items = monitoring.schedules(TODAY)
        self.assertTrue(all(not i["loaded"] and i["days_left"] is None for i in items))
        problems = monitoring.problems_of({}, {"state": "unknown"}, items)
        self.assertEqual(problems, ["schedule_not_loaded:buses", "schedule_not_loaded:lirr"])


class ProblemsTests(TestCase):
    def test_problems_most_urgent_first(self):
        feeds = monitoring.feeds_summary({"nyct%2Fgtfs": 10, "nyct%2Fgtfs-l": None, "lirr%2Fgtfs-lirr": 900})
        schedules = [monitoring.schedule_summary("buses", "20261220", TODAY),
                     monitoring.schedule_summary("lirr", "20270110", TODAY)]
        problems = monitoring.problems_of(feeds, {"state": "stale"}, schedules)
        self.assertEqual(problems, ["schedule_expired:buses", "feed_down:nyct%2Fgtfs-l", "feed_stale:lirr%2Fgtfs-lirr",
                                    "elevators_stale", "schedule_expiring:lirr"])

    def test_all_fresh_is_ok(self):
        feeds = monitoring.feeds_summary({"nyct%2Fgtfs": 10})
        self.assertEqual(monitoring.problems_of(feeds, {"state": "unknown"}, []), [])


class AlertsTests(TestCase):
    def test_no_alerts_saved_is_unknown(self):
        self.assertEqual(monitoring.alerts_summary(), {"age_s": None, "state": "unknown"})

    def test_age_of_newest_alert(self):
        ServiceAlert.objects.create(alert_id="a1", header="Delays")
        newest = ServiceAlert.objects.get().fetched_at
        info = monitoring.alerts_summary(now=newest + timedelta(minutes=90))
        self.assertEqual(info, {"age_s": 5400, "state": "stale"})


class HealthTests(TestCase):
    def setUp(self):
        elevators.reset_cache()

    def _health(self, ages):
        from . import arrivals

        def feed_data(feed):
            if ages.get(feed) is None:
                raise OSError("unreachable")
            return {}

        with mock.patch.object(arrivals, "feed_data", side_effect=feed_data), \
                mock.patch.object(arrivals, "feed_age", side_effect=lambda feed: ages.get(feed)):
            return self.client.get("/api/health/")

    def test_health_has_monitoring_block_and_keeps_old_fields(self):
        from . import arrivals

        response = self._health({feed: 12 for feed in arrivals.FEEDS})
        data = response.json()
        self.assertIn("feed_ages", data, "older clients and the deploy checks read this")
        block = data["monitoring"]
        self.assertEqual(set(block["feeds"]), set(arrivals.FEEDS))
        self.assertTrue(all(f["state"] == "fresh" for f in block["feeds"].values()))
        self.assertEqual(block["elevators"]["state"], "unknown")
        self.assertIn("thresholds", block)
        self.assertNotIn("feed_down:nyct%2Fgtfs", block["problems"])

    def test_a_down_feed_degrades_monitoring_but_not_the_http_status(self):
        from . import arrivals

        ages = {feed: 12 for feed in arrivals.FEEDS}
        ages["nyct%2Fgtfs-ace"] = None
        response = self._health(ages)
        self.assertEqual(response.status_code, 200)
        block = response.json()["monitoring"]
        self.assertEqual(block["status"], "degraded")
        self.assertIn("feed_down:nyct%2Fgtfs-ace", block["problems"])
        self.assertEqual(block["feeds"]["nyct%2Fgtfs-ace"], {"age_s": None, "state": "down"})

    def test_bus_schedule_expiry_shows_up(self):
        from . import arrivals

        with mock.patch.object(monitoring, "schedules",
                               return_value=[monitoring.schedule_summary("buses", "20270102", TODAY + timedelta(days=11))]):
            block = self._health({feed: 1 for feed in arrivals.FEEDS}).json()["monitoring"]
        self.assertEqual(block["problems"], ["schedule_expired:buses"])
        self.assertEqual(block["status"], "degraded")

    def test_checked_at_is_new_york_time(self):
        from . import arrivals

        block = self._health({feed: 1 for feed in arrivals.FEEDS}).json()["monitoring"]
        self.assertRegex(block["checked_at"], r"-0[45]:00$")


class FailSafeTests(TestCase):
    def test_a_broken_part_degrades_the_block_instead_of_failing_health(self):
        from . import arrivals

        with mock.patch.object(monitoring, "schedules", side_effect=RuntimeError("boom")), \
                mock.patch.object(arrivals, "feed_data", return_value={}), \
                mock.patch.object(arrivals, "feed_age", return_value=5), \
                self.assertLogs("myapp.monitoring", level="ERROR"):
            response = self.client.get("/api/health/")
        self.assertEqual(response.status_code, 200)
        block = response.json()["monitoring"]
        self.assertEqual(block["status"], "degraded")
        self.assertEqual(block["problems"], ["monitoring_error"])


class NoNetworkTests(TestCase):
    def test_summary_downloads_nothing(self):
        with mock.patch("urllib.request.urlopen", side_effect=AssertionError("no downloads")):
            block = monitoring.summary({"nyct%2Fgtfs": 3}, today=TODAY, now=timezone.now())
        self.assertIn(block["status"], {"ok", "degraded"})
