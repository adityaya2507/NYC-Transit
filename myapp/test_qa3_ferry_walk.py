"""QA3-13: the walk from Bowling Green (4, 5) to the Staten Island Ferry costs nothing, so the planner must not
search as if it did.

`fares.py` prices subway, ferry, then the Staten Island Railway as one $3 fare (SI_FERRY_SUBWAY lists Bowling Green),
but `router.raptor` adds STREET_WALK_TOLL_SECONDS (20 minutes, for paying at a second set of gates) to that walk, so
the boat it makes looks 20 minutes further away and the planner sends people round by the R to Whitehall St instead.

Offline: the bundled 2017 timetable and the ferry's published times. Red on `main` until the planner is fixed."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from . import planner, timetable

FIXTURE = Path(__file__).parent / "testdata" / "timetable_2017.json.gz"
SATURDAY_EVENING = datetime(2017, 7, 15, 17, 45, tzinfo=timetable.NEW_YORK)
ST_103_LEX, BOWLING_GREEN, NEW_DORP, ST_GEORGE = "395", "414", "510", "501"


class FerryWalkTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, start, goal):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            answer = planner.plan_timed(start=start, goal=goal, depart=SATURDAY_EVENING, live=False,
                                        table=self.table, avoid=("bus",))
        self.assertTrue(answer and answer["options"])
        return answer["options"]

    def arrival(self, options):
        first = min(options, key=lambda o: o["arrive_at"])
        return datetime.fromtimestamp(first["arrive_at"], timetable.NEW_YORK).strftime("%H:%M")

    def test_change_from_the_4_to_the_ferry(self):
        """6, 4 to Bowling Green 18:18, 18:30 boat, 19:06 train from St George: New Dorp 19:25 for one $3 fare."""
        options = self.plan(ST_103_LEX, NEW_DORP)
        self.assertLessEqual(self.arrival(options), "19:25")
        self.assertEqual(min(o["fare"]["total"] for o in options), 3.0)

    def test_starting_next_to_the_ferry(self):
        """Bowling Green is a 5-minute walk from the 18:00 boat, which is free. No train is needed."""
        options = self.plan(BOWLING_GREEN, ST_GEORGE)
        self.assertLessEqual(self.arrival(options), "18:25")
        self.assertEqual(min(o["fare"]["total"] for o in options), 0)
