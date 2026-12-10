"""Routing across the city (R2): all five boroughs, both airports, long and short trips, rush hour,
weekends and the middle of the night.

Planned on the bundled 2017 MTA subway timetable and the bundled MTA bus schedule (real trains and
buses; the bus schedule uses the same weekday from its own dates), with no live data, so the
answers are deterministic. Each case says what a sensible answer must look like, not the exact
trains: every option must be possible to ride (times only go forward, changes take time) and arrive
within a sane bound; some cases also need a particular kind of transport.
"""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, planner, timetable
from myapp import transit as tr

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
NY = timetable.NEW_YORK
WED, SAT, SUN = 12, 15, 16  # July 2017

PLACES = {
    # Manhattan
    "times_sq": (40.7580, -73.9855), "washington_heights": (40.8517, -73.9375), "lower_east_side": (40.7150, -73.9843),
    # Brooklyn
    "coney_island": (40.5755, -73.9707), "williamsburg": (40.7140, -73.9614), "bay_ridge": (40.6226, -74.0282),
    # Queens
    "flushing": (40.7596, -73.8300), "jamaica": (40.7027, -73.7890), "bellerose": (40.7340, -73.7170),
    # The Bronx
    "fordham": (40.8610, -73.8905), "co_op_city": (40.8740, -73.8294),
    # Staten Island
    "st_george": (40.6437, -74.0736), "tottenville": (40.5127, -74.2513), "si_mall": (40.5822, -74.1686),
    # Airports (terminal frontages)
    "jfk_t4": (40.6441, -73.7822), "lga_b": (40.7743, -73.8726),
}

# (from, to, day, hour, minute, longest acceptable trip in minutes, kinds of transport one option must use)
CASES = [
    ("times_sq", "coney_island", WED, 8, 15, 80, set()),              # Manhattan -> Brooklyn, rush hour, long
    ("washington_heights", "bay_ridge", WED, 17, 30, 110, set()),     # the length of the city
    ("lower_east_side", "flushing", SAT, 14, 0, 90, set()),           # weekend, Manhattan -> Queens
    ("williamsburg", "fordham", SUN, 2, 30, 120, set()),              # Sunday 2:30 a.m., Brooklyn -> Bronx
    ("co_op_city", "times_sq", WED, 8, 0, 110, {"bus"}),              # no subway in Co-op City
    ("bellerose", "jamaica", WED, 12, 0, 75, {"bus"}),                # eastern Queens, bus country
    ("st_george", "tottenville", WED, 8, 0, 60, {"subway"}),          # the Staten Island Railway
    ("si_mall", "times_sq", WED, 8, 0, 150, {"bus"}),                 # Staten Island interior -> Manhattan
    ("tottenville", "coney_island", SAT, 11, 0, 180, {"ferry"}),      # via the Staten Island Ferry
    ("times_sq", "jfk_t4", WED, 10, 0, 130, set()),                   # JFK (AirTrain not modelled yet)
    ("lga_b", "times_sq", WED, 18, 0, 90, {"bus"}),                   # LaGuardia has no rail link: a bus first
    ("jfk_t4", "lga_b", SAT, 12, 0, 150, {"bus"}),                    # airport to airport
    ("times_sq", "lower_east_side", WED, 23, 45, 45, set()),          # short, late evening
]


class RoutingMatrixTests(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))
        buses.current(wait_seconds=60)

    def plan(self, a, b, day, hour, minute, **kw):
        when = datetime(2017, 7, day, hour, minute, tzinfo=NY)
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return when, planner.plan_timed(location=PLACES[a], goal_point=PLACES[b], start_name=a, goal_name=b,
                                            depart=when, live=False, table=self.table, **kw)

    def check_rideable(self, option, when, label):
        rides = [leg for leg in option["legs"] if leg["kind"] == "ride"]
        self.assertTrue(rides, f"{label}: no ride")
        self.assertGreaterEqual(option["leave_at"], when.timestamp() - 60, f"{label}: leaves before asked")
        self.assertGreater(option["arrive_at"], option["leave_at"], label)
        previous = None
        for leg in rides:
            self.assertLess(leg["depart"], leg["arrive"], label)
            self.assertGreaterEqual(len(leg["stops"]), 2, label)
            self.assertTrue(all(a["time"] <= b["time"] for a, b in zip(leg["stops"], leg["stops"][1:])), f"{label}: stop times go back")
            if previous is not None:
                self.assertGreaterEqual(leg["depart"], previous["arrive"], f"{label}: boards before the last ride arrives")
            previous = leg
        self.assertLessEqual(rides[-1]["arrive"], option["arrive_at"], label)
        for leg in option["legs"]:
            self.assertGreaterEqual(leg["minutes"], 0, label)

    def test_every_case_gets_a_rideable_sensible_answer(self):
        for a, b, day, hour, minute, longest, needs in CASES:
            label = f"{a} -> {b} ({day} Jul {hour:02}:{minute:02})"
            with self.subTest(label):
                when, result = self.plan(a, b, day, hour, minute)
                self.assertTrue(result and result["options"], f"{label}: no route")
                for option in result["options"]:
                    self.check_rideable(option, when, label)
                best = result["options"][0]
                self.assertLessEqual(best["minutes"], longest, f"{label}: {best['minutes']} min")
                if needs:
                    used = [{leg.get("mode") or "subway" for leg in o["legs"] if leg["kind"] == "ride"} for o in result["options"]]
                    self.assertTrue(any(needs <= u for u in used), f"{label}: no option by {needs} ({used})")

    def test_overnight_trips_wait_for_night_service(self):
        when, result = self.plan("williamsburg", "fordham", SUN, 2, 30)
        best = result["options"][0]
        first = next(leg for leg in best["legs"] if leg["kind"] == "ride")
        self.assertGreaterEqual(first["depart"], when.timestamp())
        # Overnight trains run every 20 minutes, not every 4: the trip is longer than at midday.
        _, midday = self.plan("williamsburg", "fordham", WED, 12, 0)
        self.assertGreater(best["minutes"], midday["options"][0]["minutes"])

    def test_two_addresses_at_the_same_spot_need_no_ride(self):
        _, result = self.plan("flushing", "flushing", WED, 9, 0)
        self.assertTrue(result["same_place"])
        self.assertEqual(result["options"], [])
        self.assertTrue(tr.same_spot((40.7596, -73.8300), (40.7600, -73.8305)))
        self.assertFalse(tr.same_spot((40.7596, -73.8300), (40.7700, -73.8300)))
        self.assertFalse(tr.same_spot(None, (40.7596, -73.8300)))
        typical = tr.plan_trip(location=PLACES["flushing"], goal_point=PLACES["flushing"])
        self.assertTrue(typical["same_place"])

    def test_preferences_hold_across_the_boroughs(self):
        for a, b, day, hour, minute, _, needs in CASES:
            if "bus" in needs or "ferry" in needs:
                continue
            with self.subTest(f"{a} -> {b} without buses"):
                _, result = self.plan(a, b, day, hour, minute, avoid={"bus"})
                for option in (result or {}).get("options", []):
                    self.assertNotIn("bus", {leg.get("mode") for leg in option["legs"] if leg["kind"] == "ride"})
