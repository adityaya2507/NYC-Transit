"""CL-02: the bus schedule says when it runs out, and trips say when bus times come from a stand-in week."""
import io
from datetime import date, datetime
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.test import SimpleTestCase

from . import buses, lines, planner, timetable

CLARK_ST = "334"
BELLEROSE_ADDRESS = (40.734, -73.717)  # 84-42 250 St, as in test_nav


class CoverageTests(SimpleTestCase):
    def test_days_left_and_flags(self):
        self.assertEqual(buses.coverage("20270102", date(2026, 12, 1)),
                         {"days_left": 32, "expiring": False, "expired": False})
        self.assertEqual(buses.coverage("20270102", date(2026, 12, 21)),
                         {"days_left": 12, "expiring": True, "expired": False})
        self.assertEqual(buses.coverage("20270102", date(2027, 1, 2)),
                         {"days_left": 0, "expiring": True, "expired": False})  # the last day still has service
        self.assertEqual(buses.coverage("20270102", date(2027, 1, 3)),
                         {"days_left": -1, "expiring": False, "expired": True})

    def test_warning_starts_exactly_at_the_threshold(self):
        last = date(2027, 1, 2)
        just_inside = date.fromordinal(last.toordinal() - buses.EXPIRY_WARNING_DAYS)
        self.assertTrue(buses.coverage("20270102", just_inside)["expiring"])
        self.assertFalse(buses.coverage("20270102", date.fromordinal(just_inside.toordinal() - 1))["expiring"])

    def test_unknown_end(self):
        self.assertEqual(buses.coverage(None), {"days_left": None, "expiring": False, "expired": False})

    def test_status_reports_coverage_of_the_loaded_schedule(self):
        schedule = buses.current(wait_seconds=60)
        self.assertIsNotNone(schedule)
        status = buses.status(today=date(2000, 1, 1))
        for key in ("days_left", "expiring", "expired", "covers"):
            self.assertIn(key, status)
        self.assertFalse(status["expired"])
        self.assertTrue(buses.status(today=date(2100, 1, 1))["expired"])

    def test_health_shows_the_bus_expiry(self):
        buses.current(wait_seconds=60)
        with patch("myapp.arrivals.feed_data", side_effect=OSError("no network in tests")), \
                patch("myapp.views.database_health", return_value={"ok": True}):
            body = self.client.get("/api/health/").json()
        self.assertIn("days_left", body["buses"])
        self.assertIn("expiring", body["buses"])

    def test_covers_command_prints_first_last_and_days_left(self):
        out = io.StringIO()
        call_command("build_bus_data", covers=str(buses.BUNDLED_PATH), stdout=out)
        first, last, left = out.getvalue().split()
        self.assertTrue(first.isdigit() and len(first) == 8 and last >= first)
        self.assertEqual(int(left), buses.coverage(last)["days_left"])


class OutdatedBusTimesTests(SimpleTestCase):
    """Clark St -> Bellerose rides a Jamaica bus. The test subway timetable is from 2017, a day the bus
    schedule doesn't cover, so the bus times there come from a stand-in week."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(Path(__file__).parent / "testdata" / "timetable_2017.json.gz"))
        cls.schedule = buses.current(wait_seconds=60)

    def plan(self):
        when = datetime(2017, 7, 12, 17, 0, tzinfo=lines.NEW_YORK)
        with patch("myapp.timetable.current", return_value=self.table):
            return planner.plan_timed(start=CLARK_ST, goal_point=BELLEROSE_ADDRESS, goal_name="84-42 250 Street",
                                      depart=when, live=False)

    def bus_options(self, answer):
        return [o for o in answer["options"] if o.get("bus")]

    def test_bus_legs_outside_the_schedule_are_flagged(self):
        options = self.bus_options(self.plan())
        self.assertTrue(options)
        for option in options:
            self.assertTrue(option.get("bus_schedule_outdated"))
            for leg in option["legs"]:
                if leg.get("mode") == "bus":
                    self.assertTrue(leg.get("schedule_outdated"))
                elif leg["kind"] == "ride":
                    self.assertNotIn("schedule_outdated", leg)  # only the bus times are stand-ins

    def test_bus_legs_inside_the_schedule_are_not_flagged(self):
        real = buses.Buses.reference_day
        with patch.object(buses.Buses, "reference_day", lambda self, day: (real(self, day)[0], True)):
            options = self.bus_options(self.plan())
        self.assertTrue(options)
        for option in options:
            self.assertNotIn("bus_schedule_outdated", option)
            self.assertFalse(any(leg.get("schedule_outdated") for leg in option["legs"]))
