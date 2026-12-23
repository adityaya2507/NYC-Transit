"""CL-15 (BUG-39): trips that run past midnight use the next service day's trains, on every mode."""
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from . import buses, ferry, planner, schedule, timetable

HOUR = 3600
DAY_24H = 24 * HOUR
WEDNESDAY, FRIDAY = date(2027, 1, 13), date(2027, 1, 15)
SPRING_FORWARD, FALL_BACK = date(2027, 3, 14), date(2027, 11, 7)
ONE_AM, SIX_AM, LATE_TRAIN = HOUR, 6 * HOUR, 24 * HOUR + 600
SERVICES = {
    "WKD": {"days": "1111100", "start": "", "end": "", "add": [], "remove": []},
    "WKE": {"days": "0000011", "start": "", "end": "", "add": [], "remove": []},
}

# Pairs that got no timed answer, or one 10+ minutes too slow, before the fix (23:50 on a Wednesday).
PAIRS = [("15", "502"), ("435", "35"), ("445", "137"), ("514", "287")]
BOARD_STATION = "293"  # Van Cortlandt Park-242 St: a 1 train starts there just after midnight


def table(weekday=(ONE_AM, SIX_AM, LATE_TRAIN), weekend=(2 * HOUR,)):
    return timetable.Timetable({"built": "test", "services": SERVICES, "patterns": [
        {"route": "1", "dir": "N", "stops": ["A", "B"], "offsets": [0, 1200], "trips": {"WKD": list(weekday), "WKE": list(weekend)}}]})


def real_times(day, starts):
    return {timetable.midnight_epoch(day) + s for s in starts}


class TimetableTests(SimpleTestCase):
    def test_a_day_goes_on_into_the_next_mornings_trains(self):
        starts = table().starts_for(WEDNESDAY)[0]
        self.assertIn(DAY_24H + ONE_AM, starts)
        self.assertNotIn(DAY_24H + SIX_AM, starts)  # beyond NEXT_DAY_SECONDS: plan that one tomorrow
        self.assertEqual(starts, sorted(starts))

    def test_friday_night_runs_into_saturdays_service_not_another_weekday(self):
        starts = table().starts_for(FRIDAY)[0]
        self.assertIn(DAY_24H + 2 * HOUR, starts)
        self.assertNotIn(DAY_24H + ONE_AM, starts)

    def test_no_train_is_listed_twice(self):
        for offset in range(7):
            starts = table().starts_for(WEDNESDAY + timedelta(days=offset))[0]
            self.assertEqual(len(starts), len(set(starts)))

    def test_the_clock_change_moves_no_train(self):
        for change in (SPRING_FORWARD, FALL_BACK):
            eve = change - timedelta(days=1)
            tomorrow = {timetable.midnight_epoch(change) + 2 * HOUR}
            self.assertLessEqual(tomorrow, real_times(eve, table().starts_for(eve)[0]))
            self.assertLessEqual(tomorrow, real_times(change, table().starts_for(change)[0]))


class OtherModesTests(SimpleTestCase):
    def test_the_ferry_keeps_sailing_after_midnight(self):
        for day in (WEDNESDAY, SPRING_FORWARD - timedelta(days=1), FALL_BACK - timedelta(days=1)):
            after = day + timedelta(days=1)
            for route in ferry.routes(day):
                self.assertIn(timetable.midnight_epoch(after) + HOUR // 2, real_times(day, route.starts))
                self.assertEqual(route.starts, sorted(set(route.starts)))

    def test_last_nights_boats_come_from_last_nights_timetable(self):
        monday = date(2027, 1, 11)  # Sunday's boats, not a weekday's, are still out just after midnight
        late = [s for s in ferry.routes(monday)[0].starts if s < 0]
        self.assertEqual(late, [s - DAY_24H for s in ferry.departures(ferry.RUSH_FROM_ST_GEORGE, False)
                                if s + ferry.CROSSING_SECONDS > DAY_24H])

    def bus_schedule(self):
        b = buses.Buses.__new__(buses.Buses)
        b.services = {k: dict(v, start="20270101", end="20271231") for k, v in SERVICES.items()}
        b.first, b.last, b._days, b._stand_ins = "20270101", "20271231", {}, {}
        pattern = type("Pattern", (), {})()
        pattern.offsets, pattern.trips = [0, 1200], {"WKD": [ONE_AM, SIX_AM, LATE_TRAIN], "WKE": [2 * HOUR]}
        b.patterns = [pattern]
        return b

    def test_buses_after_midnight_belong_to_the_next_day(self):
        b = self.bus_schedule()
        self.assertEqual(b.starts(0, WEDNESDAY), [LATE_TRAIN - DAY_24H, ONE_AM, SIX_AM, LATE_TRAIN, DAY_24H + ONE_AM])
        self.assertIn(DAY_24H + 2 * HOUR, b.starts(0, FRIDAY))

    def test_overnight_buses_keep_their_real_time_when_the_clocks_change(self):
        b = self.bus_schedule()
        for change in (SPRING_FORWARD, FALL_BACK):
            still_out = timetable.day_length_before(change) - 600  # leaves 10 min before the new day's 00:00, runs 20
            b.patterns[0].trips["WKE"], b._days = [still_out], {}
            late = timetable.midnight_epoch(change - timedelta(days=1)) + still_out
            self.assertIn(late, real_times(change, b.starts(0, change)))


class LiveTrainTests(SimpleTestCase):
    """A live trip's start counts from its own service day, whichever side of midnight we plan from."""

    def cutoff(self, day, trip_day, origin):
        now = timetable.midnight_epoch(day) + 23 * HOUR
        trip = {"id": "t", "route": "2", "dir": "S", "origin": origin, "date": trip_day.strftime("%Y%m%d"), "last": "230",
                "stops": [("227S", now + 600, now + 600), ("230S", now + 900, now + 900)]}
        gone = {"id": "c", "route": "3", "dir": "S", "origin": origin, "date": trip["date"]}
        full = {"trips": [trip], "cancelled": [gone], "timestamp": now}
        empty = {"trips": [], "timestamp": now}
        with patch("myapp.arrivals.feed_data", side_effect=lambda f: full if f == "nyct%2Fgtfs" else empty):
            _, cutoff, cancelled, _, _ = planner._live_trips(day, now)
        self.assertEqual(cancelled[("3", "S")], {cutoff[("2", "S")] - 1})
        return cutoff[("2", "S")] - 1

    def test_yesterday_today_and_tomorrow(self):
        self.assertEqual(self.cutoff(WEDNESDAY, WEDNESDAY, 600), 600)
        self.assertEqual(self.cutoff(WEDNESDAY, WEDNESDAY + timedelta(days=1), 600), DAY_24H + 600)
        self.assertEqual(self.cutoff(WEDNESDAY, WEDNESDAY - timedelta(days=1), 23 * HOUR), -HOUR)


class LateEveningTripTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(Path(__file__).parent / "testdata" / "timetable_2017.json.gz"))

    def test_a_trip_just_before_midnight_never_beats_nor_trails_the_same_wait_after_it(self):
        """Leaving at 23:50 can't arrive later than waiting on the platform and leaving at 00:05."""
        with patch("myapp.timetable.current", return_value=self.table):
            arrive = {}
            for start, goal in PAIRS:
                for when in (datetime(2017, 7, 12, 23, 50), datetime(2017, 7, 13, 0, 5)):
                    answer = planner.plan_timed(start=start, goal=goal, live=False, avoid=("bus",),
                                                depart=when.replace(tzinfo=timetable.NEW_YORK))
                    self.assertTrue(answer and answer["options"], f"no trip {start} -> {goal} at {when:%H:%M}")
                    arrive[when.day] = min(o["arrive_at"] for o in answer["options"])
                self.assertLessEqual(arrive[12], arrive[13], f"{start} -> {goal}")

    def test_the_station_board_lists_trains_after_midnight(self):
        now = int(datetime(2017, 7, 12, 23, 40, tzinfo=timetable.NEW_YORK).timestamp())
        found = schedule.departures(["1", "2", "3", "A", "N", "Q", "R", "7", "F"], "S", BOARD_STATION, now, table=self.table)
        self.assertTrue(any(d["date"] == "20170713" for d in found))
