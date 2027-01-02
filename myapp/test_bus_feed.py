"""CL-02: the bus schedule says when it runs out, and trips say when bus times come from a stand-in week."""
import io
from datetime import date, datetime
from pathlib import Path
from unittest import mock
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
                patch("myapp.arrivals.refresh_in_background", return_value=False), \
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


class StandInDayTests(SimpleTestCase):
    """After the schedule ends, a weekday borrows an ordinary week, never a holiday (New Year's Day
    runs a Sunday schedule; 28-31 Dec is a school-recess week). Built from a tiny made-up feed."""

    def schedule(self):
        weekdays = {"days": "1111100", "start": "20261201", "end": "20270102", "add": [], "remove": []}
        sunday = {"days": "0000001", "start": "20261201", "end": "20270102", "add": ["20261225", "20270101"], "remove": []}
        b = buses.Buses.__new__(buses.Buses)
        b.services = {"WKD": dict(weekdays, remove=["20261225", "20270101"]), "SUN": sunday}
        b.first, b.last, b._stand_ins = "20261201", "20270102", {}
        return b

    def test_a_friday_after_the_end_skips_new_years_day_and_christmas(self):
        ref, exact = self.schedule().reference_day(date(2027, 1, 8))
        self.assertFalse(exact)
        self.assertEqual(ref, date(2026, 12, 18))  # not 1 Jan (holiday) or 25 Dec (holiday)

    def test_an_ordinary_weekday_is_the_nearest_one(self):
        self.assertEqual(self.schedule().reference_day(date(2027, 1, 7))[0], date(2026, 12, 31))

    def test_when_every_candidate_is_special_the_nearest_is_used(self):
        b = self.schedule()
        for s in b.services.values():
            s["add"] = s["add"] + ["20261218", "20261211"]  # the four Fridays before 8 Jan are all special
        self.assertEqual(b.reference_day(date(2027, 1, 8))[0], date(2027, 1, 1))

    def test_inside_the_schedule_nothing_changes(self):
        self.assertEqual(self.schedule().reference_day(date(2026, 12, 25)), (date(2026, 12, 25), True))

    def test_each_feed_gets_its_own_stand_in(self):
        # CL-30 (BUG-58): the Staten Island feed starts later than the others. A Saturday before the
        # schedule borrows a Saturday each feed covers, so Staten Island isn't left without buses.
        b = buses.Buses.__new__(buses.Buses)
        sat = {"days": "0000010", "add": [], "remove": []}
        b.services = {"m:SAT": dict(sat, start="20261008", end="20270102"), "si:SAT": dict(sat, start="20261012", end="20270102")}
        b.first, b.last, b._stand_ins = "20261008", "20270102", {}
        self.assertEqual(b.services_on(date(2017, 7, 15)), {"m:SAT", "si:SAT"})
        self.assertFalse(b.reference_day(date(2017, 7, 15))[1])
        self.assertEqual(b.services_on(date(2026, 10, 10)), {"m:SAT", "si:SAT"})  # SI has no 10 Oct: its own Saturday
        self.assertFalse(b.reference_day(date(2026, 10, 10))[1])  # so those times are a stand-in
        self.assertEqual(b.reference_day(date(2026, 10, 17)), (date(2026, 10, 17), True))

    def test_a_partial_first_day_is_not_a_stand_in(self):
        # A feed's first day can carry only a handful of trips (the old feed ran the rest): skip it.
        b = buses.Buses.__new__(buses.Buses)
        b.services = {"q:WKD": {"days": "1111100", "start": "20261009", "end": "20270102", "add": [], "remove": []},
                      "q:FEW": {"days": "1111001", "start": "20261008", "end": "20270102", "add": [], "remove": []}}
        b.first, b.last, b._stand_ins = "20261008", "20270102", {}
        b.patterns = [mock.Mock(trips={"q:WKD": [1] * 50, "q:FEW": [1]})]
        ref, exact = b.reference_day(date(2017, 7, 13))  # a Thursday before the schedule
        self.assertEqual((ref, exact), (date(2026, 10, 15), False))
        self.assertEqual(b.services_on(date(2017, 7, 13)), {"q:WKD", "q:FEW"})

    def stub_first_day_schedule(self, stub_trips):
        # A2-24: like the MTA's feed to 27 Mar 2027, whose first day (Sat 2 Jan) runs 14 trips.
        b = buses.Buses.__new__(buses.Buses)
        b.services = {"m:STUB": {"days": "0000010", "start": "20270102", "end": "20270102", "add": [], "remove": []},
                      "m:SAT": {"days": "0000010", "start": "20270109", "end": "20270327", "add": [], "remove": []},
                      "m:WKD": {"days": "1111100", "start": "20270104", "end": "20270327", "add": [], "remove": []}}
        b.first, b.last, b._stand_ins = "20270102", "20270327", {}
        b.patterns = [mock.Mock(trips={"m:STUB": [1] * stub_trips, "m:SAT": [1] * 50, "m:WKD": [1] * 80})]
        return b

    def test_a_stub_first_day_is_not_a_covered_day(self):
        b = self.stub_first_day_schedule(1)
        self.assertEqual(b.services_on(date(2027, 1, 2)), {"m:SAT"})  # the next Saturday's service stands in
        self.assertEqual(b.reference_day(date(2027, 1, 2)), (date(2027, 1, 2), False))  # so it's an estimate
        self.assertEqual(b.reference_day(date(2027, 1, 9)), (date(2027, 1, 9), True))
        self.assertEqual(b.reference_day(date(2027, 1, 4)), (date(2027, 1, 4), True))

    def test_a_full_first_day_is_still_covered(self):
        b = self.stub_first_day_schedule(40)  # at least FULL_DAY_SHARE of the next Saturday's 50
        self.assertEqual(b.services_on(date(2027, 1, 2)), {"m:STUB"})
        self.assertEqual(b.reference_day(date(2027, 1, 2)), (date(2027, 1, 2), True))

    def test_the_bundled_schedule_has_buses_in_every_borough_on_every_stand_in_day(self):
        schedule = buses.current(wait_seconds=60)
        self.assertIsNotNone(schedule)
        for day in (date(2017, 7, d) for d in range(10, 17)):  # the test timetable's week
            active = schedule.services_on(day)
            feeds = {sid.split(":")[0] for sid in active}
            self.assertEqual(feeds, {sid.split(":")[0] for sid in schedule.services}, day)
            trips = sum(len(p.trips.get(sid, ())) for p in schedule.patterns for sid in active)
            self.assertGreater(trips, 20000, day)

    def test_the_bundled_schedule_gives_fridays_in_january_a_full_weekday(self):
        schedule = buses.current(wait_seconds=60)
        self.assertIsNotNone(schedule)
        ref, exact = schedule.reference_day(date(2027, 1, 8))
        if exact:
            self.skipTest("the bundled bus schedule already covers 8 Jan 2027")
        self.assertEqual(ref.weekday(), 4)
        stamp = ref.strftime("%Y%m%d")
        self.assertFalse(any(stamp in s["add"] for s in schedule.services.values()), ref)


class AfterTheScheduleEndsTests(SimpleTestCase):
    """A2-02: the bundled schedule ends on Sat 2 Jan 2027 and no newer MTA feed is out yet (27 Dec)."""

    def recess_schedule(self):
        # A Monday service and, for 28-30 Dec only, its own reduced recess service: the way the MTA's Bronx,
        # Brooklyn, Manhattan and Queens feeds mark that week (calendar.txt, nothing in calendar_dates).
        b = buses.Buses.__new__(buses.Buses)
        b.services = {"m:SCHOOL": {"days": "1111100", "start": "20261008", "end": "20261223", "add": [], "remove": []},
                      "m:RECESS": {"days": "1111100", "start": "20261228", "end": "20261231", "add": [], "remove": []},
                      "m:SAT": {"days": "0000010", "start": "20261008", "end": "20270102", "add": [], "remove": []}}
        b.first, b.last, b._stand_ins = "20261008", "20270102", {}
        b.patterns = [mock.Mock(trips={"m:SCHOOL": [1] * 100, "m:RECESS": [1] * 88, "m:SAT": [1] * 70})]
        return b

    def test_a_monday_after_the_end_borrows_a_school_week_not_the_recess_week(self):
        ref, exact = self.recess_schedule().reference_day(date(2027, 1, 4))
        self.assertFalse(exact)
        self.assertEqual(ref, date(2026, 12, 21))  # not 28 Dec

    def test_a_day_inside_the_recess_week_is_still_itself(self):
        self.assertEqual(self.recess_schedule().reference_day(date(2026, 12, 28)), (date(2026, 12, 28), True))

    def test_small_differences_keep_the_nearest_day(self):
        b = self.recess_schedule()
        b.patterns = [mock.Mock(trips={"m:SCHOOL": [1] * 100, "m:RECESS": [1] * 99, "m:SAT": [1] * 70})]
        self.assertEqual(b.reference_day(date(2027, 1, 4))[0], date(2026, 12, 28))

    def test_the_bundled_schedule_gives_january_weekdays_a_school_week(self):
        schedule = buses.current(wait_seconds=60)
        self.assertIsNotNone(schedule)
        for day in (date(2027, 1, d) for d in (4, 5, 6)):  # Mon-Wed after the end
            if schedule.reference_day(day)[1]:
                self.skipTest("the bundled bus schedule already covers January 2027")
            for name in schedule._feeds():
                used = schedule._feed_day(name, day)[0]
                self.assertNotIn(used, (date(2026, 12, 28), date(2026, 12, 29), date(2026, 12, 30)), (name, day))

    def test_the_last_covered_day_is_exact_and_the_next_is_flagged(self):
        schedule = buses.current(wait_seconds=60)
        if schedule.last != "20270102":
            self.skipTest("the bundled bus schedule has been renewed")
        self.assertEqual(schedule.reference_day(date(2027, 1, 2)), (date(2027, 1, 2), True))
        self.assertEqual(schedule.reference_day(date(2027, 1, 3)), (date(2026, 12, 27), False))  # a Sunday
        self.assertFalse(buses.status(today=date(2027, 1, 2))["expired"])
        self.assertTrue(buses.status(today=date(2027, 1, 3))["expired"])


class LateBusAfterTheLastDayTests(SimpleTestCase):
    """A2-02: late on the last covered day, a bus after midnight is one of the next day's (stand-in) trips."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(Path(__file__).parent / "testdata" / "timetable_2017.json.gz"))
        cls.schedule = buses.current(wait_seconds=60)

    def plan(self, when, covered):
        """Plan Clark St -> Bellerose at `when`, with the bus schedule covering only the days in `covered`."""
        real = buses.Buses.reference_day
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(buses.Buses, "reference_day", lambda self, day: (real(self, day)[0], day in covered)):
            answer = planner.plan_timed(start=CLARK_ST, goal_point=BELLEROSE_ADDRESS, goal_name="84-42 250 Street",
                                        depart=when, live=False)
        return [o for o in answer["options"] if o.get("bus")]

    def bus_legs(self, options):
        return [leg for o in options for leg in o["legs"] if leg.get("mode") == "bus"]

    def test_a_bus_after_midnight_is_flagged_when_the_next_day_is_not_covered(self):
        when = datetime(2017, 7, 12, 23, 30, tzinfo=lines.NEW_YORK)
        options = self.plan(when, covered={date(2017, 7, 12)})
        midnight = timetable.midnight_epoch(date(2017, 7, 13))
        late = [leg for leg in self.bus_legs(options) if leg["depart"] >= midnight]
        if not late:
            self.skipTest("no bus after midnight on this trip")
        for leg in late:
            self.assertTrue(leg.get("schedule_outdated"), leg["route"])
        for option in options:
            if any(leg in late for leg in option["legs"]):
                self.assertTrue(option.get("bus_schedule_outdated"))
        for leg in self.bus_legs(options):
            if leg["depart"] < midnight:
                self.assertNotIn("schedule_outdated", leg)  # the evening's buses are the real schedule

    def test_nothing_is_flagged_when_both_days_are_covered(self):
        when = datetime(2017, 7, 12, 23, 30, tzinfo=lines.NEW_YORK)
        options = self.plan(when, covered={date(2017, 7, 12), date(2017, 7, 13)})
        self.assertTrue(options)
        for option in options:
            self.assertNotIn("bus_schedule_outdated", option)
            self.assertFalse(any(leg.get("schedule_outdated") for leg in option["legs"]))
