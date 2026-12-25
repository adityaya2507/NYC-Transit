"""CL-46 (rider report, ChatGPT on #3, 25 Dec): 84-42 250th St, Bellerose -> Clark St. Every sensible trip starts
on the Q43, so the "different line" choice (which compares the first ride) never offered the F after it, only
Q43 -> J/Z (or E) -> A/C, although Q43 -> F gets there a minute or two later. Planned on the bundled 2017 subway
timetable and the bundled bus schedule, like test_routing_matrix."""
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


def trains_after_the_bus(option):
    rides = [leg for leg in option["legs"] if leg["kind"] == "ride"]
    if not rides or rides[0].get("mode") != "bus":
        return None
    return next((frozenset([leg["route"], *leg.get("also", [])]) for leg in rides[1:] if leg.get("mode") != "bus"), None)


class OtherTrainAfterTheBusTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def plan(self, day, hour, minute, **kw):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(location=BELLEROSE, goal=CLARK_ST, start_name="84-42 250th St", goal_name="Clark St",
                                      depart=datetime(2017, 7, day, hour, minute, tzinfo=NY), live=False, table=self.table, **kw)

    def test_two_different_trains_after_the_q43(self):
        for day, hour, minute in ((12, 8, 0), (16, 21, 29)):  # a Wednesday morning, a Sunday evening
            options = self.plan(day, hour, minute)["options"]
            trains = {trains_after_the_bus(o) for o in options} - {None}
            self.assertGreaterEqual(len(trains), 2, (day, hour, [o["routes"] for o in options]))
            self.assertTrue(any("F" in t for t in trains), [o["routes"] for o in options])

    def test_the_extra_choice_keeps_you_inside_the_fare_gates(self):
        # Wednesday 08:00: Q43 -> F -> Jay St, a street walk to Borough Hall and the 3 gets there a minute sooner
        # than Q43 -> F -> 14 St -> 2 (the rider's own route), but needs a second fare. One fare wins.
        options = self.plan(12, 8, 0)["options"]
        lead = next(o for o in options if trains_after_the_bus(o))
        other = next(o for o in options if trains_after_the_bus(o) and "F" in trains_after_the_bus(o))
        self.assertEqual(other["fare"]["total"], lead["fare"]["total"], other["routes"])
        self.assertFalse(any(leg.get("how") == tr.WALK_OUTSIDE for leg in other["legs"] if leg["kind"] == "walk" and leg.get("transfer")))

    def test_the_extra_choice_is_never_much_slower(self):
        options = self.plan(12, 8, 0)["options"]
        bus_led = [o for o in options if trains_after_the_bus(o)]
        quickest = min(o["arrive_at"] for o in bus_led)
        self.assertTrue(all(o["arrive_at"] - quickest <= planner.MAX_SLACK_SECONDS for o in bus_led))

    def test_a_search_without_the_train_after_the_bus_is_made(self):
        # Review of #145 (Codex): on today's schedule the F may not be found by any other search, so one
        # search leaves out the train the quickest bus trip takes after its bus.
        searched = []
        real = planner.router.raptor

        def raptor(routes, serving, walks, starts, goals, at, options):
            searched.append(options.allowed)
            return real(routes, serving, walks, starts, goals, at, options)

        with patch.object(planner.router, "raptor", raptor):
            self.plan(12, 8, 0)
        # The first search finds Q43 -> F; one more keeps the Q43 and leaves out the F (and finds the J/Z).
        self.assertTrue(any(allowed("Q43") and not allowed("F") and allowed("J") for allowed in searched))

    def test_the_quickest_trip_still_comes_first_among_bus_trips(self):
        options = self.plan(12, 8, 0)["options"]
        bus_led = [o for o in options if trains_after_the_bus(o)]
        self.assertEqual(bus_led[0]["arrive_at"], min(o["arrive_at"] for o in bus_led))
