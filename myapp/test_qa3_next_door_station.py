"""QA3-11: a trip from a station also considers starting at the different station next door (QA3-02's finding).

Junius St (3) and Livonia Av (L) are a five-minute walk apart. To Broadway Junction the L goes straight there for one
fare, but picking Junius St as the start only offered a ride to the next stop, a walk back and a second fare."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
JUNIUS_ST, BROADWAY_JUNCTION = "349", "184"
HEWES_ST, TWENTY_FIRST_ST = "100", "282"  # the J/M; Broadway on the G is next door, straight to 21 St


class NextDoorStationTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def options(self, start, goal):
        with patch("myapp.timetable.current", return_value=self.table):
            return planner.plan_timed(start=start, goal=goal, live=False, table=self.table, avoid=("bus",),
                                      depart=datetime(2017, 7, 12, 13, 0, tzinfo=timetable.NEW_YORK))["options"]

    def assert_one_ride_for_one_fare(self, start, goal, route):
        options = self.options(start, goal)
        rides = lambda o: [leg["route"] for leg in o["legs"] if leg["kind"] == "ride"]
        self.assertIn(([route], 3.0), [(rides(o), o["fare"]["total"]) for o in options])

    def test_junius_st_walks_to_the_l_at_livonia_av(self):
        self.assert_one_ride_for_one_fare(JUNIUS_ST, BROADWAY_JUNCTION, "L")

    def test_hewes_st_walks_to_the_g_at_broadway(self):
        self.assert_one_ride_for_one_fare(HEWES_ST, TWENTY_FIRST_ST, "G")
