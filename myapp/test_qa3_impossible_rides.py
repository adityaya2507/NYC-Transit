"""QA3-11: short step-free trips, asked the way the page asks (/api/trip/), never contain an impossible ride.

The planner tests check each planner alone. These go through the API, because when the timed planner has no option
left it hands the trip to the typical-times planner, which had its own version of the bug: BUG-89 (rides out and
back) fixed alone turned 4 of these 10 trips into BUG-84 (rides zero stops). Both fixes are needed: #172 and #229."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import TestCase

from myapp import timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
WEDNESDAY_10AM = datetime(2017, 7, 12, 10, 0, tzinfo=timetable.NEW_YORK)
# (from, to) station ids: next-door stations where at least one has no elevator, so both ends share one usable station
PAIRS = [
    ("1", "2", "Astoria-Ditmars Blvd -> Astoria Blvd"),
    ("77", "78", "Kings Hwy -> Avenue U"),
    ("135", "136", "Livonia Av -> New Lots Av"),
    ("349", "350", "Junius St -> Pennsylvania Av"),
    ("370", "371", "Whitlock Av -> Hunts Point Av"),
    ("63", "64", "62 St -> 71 St"),
    ("64", "63", "71 St -> 62 St"),
    ("MN59", "MN61", "Woodlawn -> Wakefield"),
    ("447", "L199", "Flushing-Main St -> Mets-Willets Point"),
    ("133", "134", "Atlantic Av -> Sutter Av"),
]


class ImpossibleRideTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def options(self, start, goal, table):
        a, b = tr.station(start), tr.station(goal)
        with patch("myapp.timetable.current", return_value=table):
            answer = self.client.get("/api/trip/", {
                "lat": a["lat"], "lon": a["lon"], "to_lat": b["lat"], "to_lon": b["lon"], "step_free": 1,
                "avoid": "bus", "depart": int(WEDNESDAY_10AM.timestamp())})
        self.assertEqual(answer.status_code, 200)
        return answer.json().get("options", [])

    def check(self, table):
        for start, goal, names in PAIRS:
            with self.subTest(names):
                for option in self.options(start, goal, table):
                    rides = [leg for leg in option["legs"] if leg["kind"] == "ride"]
                    for ride in rides:
                        self.assertNotEqual(ride["from"]["id"], ride["to"]["id"], "rides zero stops")
                    if rides:
                        self.assertNotEqual(rides[0]["from"]["id"], rides[-1]["to"]["id"], "rides out and back")

    def test_with_the_timetable(self):
        self.check(self.table)

    def test_right_after_a_wake_without_the_timetable(self):
        self.check(None)
