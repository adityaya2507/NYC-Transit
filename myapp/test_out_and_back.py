"""BUG-89: the timed planner offered step-free trips that ride away and back to the station they boarded at
(Account 3 on #172: 13 of 1,698 adjacent-station point trips on the 2017 fixture, Wed 10:00)."""
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"


def ride(stops, i, k):
    return ("ride", SimpleNamespace(stops=stops, route="F"), 0, i, k)


class OutAndBackTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, a, b, step_free=True):
        s = tr._stations()
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(location=(s[a]["lat"], s[a]["lon"]), goal_point=(s[b]["lat"], s[b]["lon"]),
                                      step_free=step_free, depart=datetime(2017, 7, 12, 10, 0, tzinfo=timetable.NEW_YORK),
                                      live=False, table=self.table) or {"options": []}

    def assert_no_ride_comes_back(self, answer):
        for option in answer["options"]:
            rides = [leg for leg in option["legs"] if leg["kind"] == "ride"]
            with self.subTest(option=[(leg["route"], leg["from"].get("id"), leg["to"].get("id")) for leg in rides]):
                if rides and rides[0]["from"].get("id"):  # bus stops have no station id
                    self.assertNotEqual(rides[0]["from"].get("id"), rides[-1]["to"].get("id"))

    def test_kings_hwy_to_avenue_u_on_the_f(self):
        # was the first option: F from Kings Hwy to Church Av, then F back to Kings Hwy
        self.assert_no_ride_comes_back(self.plan("250", "251"))

    def test_astoria_ditmars_to_astoria_blvd(self):
        # was: W from Astoria Blvd to 39 Av and back
        self.assert_no_ride_comes_back(self.plan("1", "2"))

    def test_the_rule(self):
        line = ["250", "245", "243"]
        self.assertTrue(planner._out_and_back({"parts": [("start",), ride(line, 0, 2), ("walk",), ride(line[::-1], 0, 2)]}))
        self.assertFalse(planner._out_and_back({"parts": [("start",), ride(line, 0, 2)]}))
        self.assertFalse(planner._out_and_back({"parts": [("start",), ride(line, 0, 1), ride(line, 1, 2)]}))
        self.assertFalse(planner._out_and_back({"parts": [("start",)]}))  # walking only
