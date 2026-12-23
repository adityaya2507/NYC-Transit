"""Daylight-saving days (CL-13, BUG-37): timetable seconds must turn back into the right clock time.

GTFS counts stop times from "noon minus 12 h" of the service day. On 14 Mar 2027 (clocks forward)
that is 23:00 the evening before; on 7 Nov 2027 (clocks back) it is 01:00. Counting from midnight
put every trip, live train and departure an hour out on those two days.
"""
from datetime import date, datetime

from django.test import SimpleTestCase

from . import timetable
from .timetable import NEW_YORK

SPRING_FORWARD = date(2027, 3, 14)
FALL_BACK = date(2027, 11, 7)
ORDINARY = date(2027, 1, 14)
HOUR = 3600
EVERY_DAY = "1111111"


def _at(day, hour, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=NEW_YORK)


def _epoch(dt):
    return int(dt.timestamp())


class ServiceDayClockTests(SimpleTestCase):
    def test_round_trip_is_exact_on_every_kind_of_day(self):
        for day in (ORDINARY, SPRING_FORWARD, FALL_BACK):
            for hour, minute in ((5, 0), (8, 0), (12, 30), (17, 45), (23, 30)):
                moment = _at(day, hour, minute)
                service, seconds = timetable.service_day(moment)
                self.assertEqual(timetable.midnight_epoch(service) + seconds, _epoch(moment),
                                 f"{moment.isoformat()} did not come back as itself")

    def test_gtfs_time_matches_the_wall_clock_after_the_change(self):
        # A train timetabled at 08:00:00 leaves at 08:00 on the clock, both change days.
        for day in (ORDINARY, SPRING_FORWARD, FALL_BACK):
            self.assertEqual(timetable.midnight_epoch(day) + 8 * HOUR, _epoch(_at(day, 8)))
            self.assertEqual(timetable.service_day(_at(day, 8)), (day, 8 * HOUR))

    def test_reference_is_noon_minus_twelve_hours(self):
        self.assertEqual(timetable.midnight_epoch(ORDINARY), _epoch(_at(ORDINARY, 0)))
        self.assertEqual(timetable.midnight_epoch(SPRING_FORWARD), _epoch(_at(date(2027, 3, 13), 23)))
        self.assertEqual(timetable.midnight_epoch(FALL_BACK), _epoch(_at(FALL_BACK, 1)))

    def test_early_hours_of_november_change_belong_to_the_day_before(self):
        # 00:30 on 7 Nov is before that day's GTFS 00:00:00 (01:00 EDT): it is Saturday's 24:30:00.
        day, seconds = timetable.service_day(_at(FALL_BACK, 0, 30))
        self.assertEqual(day, date(2027, 11, 6))
        self.assertEqual(seconds, 24 * HOUR + 30 * 60)

    def test_day_lengths(self):
        self.assertEqual(timetable.day_length_before(ORDINARY), 24 * HOUR)
        self.assertEqual(timetable.day_length_before(SPRING_FORWARD), 23 * HOUR)
        self.assertEqual(timetable.day_length_before(FALL_BACK), 25 * HOUR)
        self.assertEqual(timetable.day_length_before(date(2027, 3, 15)), 24 * HOUR)


class OvernightTrainTests(SimpleTestCase):
    def _table(self, starts):
        return timetable.Timetable({
            "built": "test",
            "services": {"ALL": {"days": EVERY_DAY, "start": "", "end": "", "add": [], "remove": []}},
            "patterns": [{"route": "1", "dir": "N", "stops": ["A", "B"], "offsets": [0, 600],
                          "trips": {"ALL": starts}}],
        })

    def test_last_nights_trains_keep_their_real_time_across_the_change(self):
        late = 25 * HOUR  # 01:00 the next morning on the previous day's clock
        table = self._table([8 * HOUR, late])
        for day in (ORDINARY, SPRING_FORWARD, FALL_BACK):
            previous = date.fromordinal(day.toordinal() - 1)
            real = timetable.midnight_epoch(previous) + late
            starts = table.starts_for(day)[0]
            carried = [s for s in starts if s < 0 or s < 8 * HOUR]
            self.assertIn(real - timetable.midnight_epoch(day), carried,
                          f"last night's 25:00 train moved on {day}")
            self.assertIn(8 * HOUR, starts)
