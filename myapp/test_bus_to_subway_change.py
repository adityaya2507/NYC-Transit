"""CL-56 (BUG-80): off a bus (or an NYC Ferry boat) and into the subway, the change isn't a bus-stop wait.

planner._legs set `how: "bus_stop"` for every change before or after a bus, so after the Q43 and a walk into
Jamaica-179 St the change for the F read "Wait at the Jamaica-179 St bus stop" (nav-core.changeHow, trip.js).
Planned on the bundled 2017 subway timetable and the bundled bus schedule, like test_bus_feeder_choice."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
BELLEROSE = (40.7330, -73.7165)  # 84-42 250th St
CLARK_ST = "334"
HOURS = (8, 13, 21)  # 12 Jul 2017, a Wednesday: the five bad changes were at these hours


class BusToSubwayChangeTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, hour, **kw):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(depart=datetime(2017, 7, 12, hour, 0, tzinfo=NY), live=False, table=self.table, **kw)

    def changes(self, **kw):
        """[(change leg, the ride after it)] over the HOURS."""
        out = []
        for hour in HOURS:
            for option in self.plan(hour, **kw)["options"]:
                legs = option["legs"]
                for i, leg in enumerate(legs):
                    if leg["kind"] == "transfer":
                        out.append((leg, next(x for x in legs[i + 1:] if x["kind"] == "ride")))
        return out

    def test_off_the_bus_into_a_station_is_not_a_bus_stop_wait(self):
        changes = self.changes(location=BELLEROSE, goal=CLARK_ST)
        into_subway = [(c, ride) for c, ride in changes if c["at"].get("id") and ride.get("mode") != "bus"]
        self.assertTrue(into_subway, "Bellerose -> Clark St changes from the Q43 to the subway")
        for change, _ in into_subway:
            self.assertNotEqual(change["how"], "bus_stop", change)
            self.assertIn(change["how"], (tr.SAME_PLATFORM, tr.OTHER_PLATFORM))

    def test_a_change_onto_a_bus_still_waits_at_the_bus_stop(self):
        changes = self.changes(start=CLARK_ST, goal_point=BELLEROSE)
        onto_bus = [c for c, ride in changes if ride.get("mode") == "bus"]
        self.assertTrue(onto_bus, "Clark St -> Bellerose ends on the Q43")
        for change in onto_bus:
            self.assertEqual(change["how"], "bus_stop")
            self.assertIsNone(change["at"].get("id"))  # a bus stop, not a station
