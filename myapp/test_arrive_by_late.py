"""A2-14 (Batch B A1-6, #3 8127994281): an arrive-by answer whose every trip is late must say the deadline is missed."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"


class OnTimeTests(SimpleTestCase):
    def test_only_trips_that_make_it_are_kept(self):
        trips = [{"arrive": 100}, {"arrive": 200}]
        self.assertEqual(planner._on_time(trips, 150), ([{"arrive": 100}], False))

    def test_when_none_makes_it_they_are_kept_and_flagged(self):
        trips = [{"arrive": 200}, {"arrive": 300}]
        self.assertEqual(planner._on_time(trips, 150), (trips, True))

    def test_no_trips_is_not_a_miss(self):
        self.assertEqual(planner._on_time([], 150), ([], False))


class ArriveByAnswerTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, deadline):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "_on_time", wraps=planner._on_time) as on_time:
            answer = planner.plan_timed(start="317", goal="338", arrive_by=deadline, live=False, table=self.table)
        return answer, on_time

    def test_an_ordinary_arrive_by_trip_is_on_time_and_not_flagged(self):
        answer, on_time = self.plan(datetime(2017, 7, 12, 10, 0, tzinfo=timetable.NEW_YORK))
        self.assertTrue(answer["options"])
        self.assertNotIn("arrive_by_missed", answer)
        self.assertTrue(on_time.called)
        deadline = datetime(2017, 7, 12, 10, 0, tzinfo=timetable.NEW_YORK).timestamp()
        self.assertTrue(all(o["arrive_at"] <= deadline for o in answer["options"]))
