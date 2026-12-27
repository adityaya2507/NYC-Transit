"""CL-52 (BUG-78, part of BUG-69): the typical-times planner picks subway and railroad stations
separately when a trip starts or ends at a place.

Bellerose (84-42 250th St, the rider's report on #3) has two LIRR stations within START_RADIUS_KM
and no subway station. Mixed together, the nearest START_CHOICES were only those LIRR stations, so
a subway-only trip had nothing it could board and `transit.plan_trip` answered "No subway route
found". planner.plan_timed already picks the two kinds apart; plan_trip now does the same.
"""
from django.test import SimpleTestCase

from myapp import transit

BELLEROSE = (40.7366, -73.7146)  # 84-42 250th St, Queens
CLARK_ST_NAME = "Clark St"


def _clark_st():
    return next(sid for sid, s in transit._stations().items() if s["name"] == CLARK_ST_NAME)


def _first_stop(option):
    return next(leg["to"]["id"] for leg in option["legs"] if leg.get("to", {}).get("id"))


class TypicalStartStationsTests(SimpleTestCase):
    def test_bellerose_is_near_only_railroad_stations(self):
        """The case itself: the shared shortlist near Bellerose is all LIRR."""
        near = transit._start_points(None, BELLEROSE)
        self.assertTrue(near)
        self.assertTrue(all(sid in transit.rail_stations() for sid, _ in near))

    def test_subway_trip_from_a_place_by_lirr_stations_is_found(self):
        result = transit.plan_trip(_clark_st(), location=BELLEROSE)
        self.assertTrue(result["options"], "a subway trip from Bellerose must not be 'no route'")
        for option in result["options"]:
            self.assertNotIn(_first_stop(option), transit.rail_stations())
            self.assertFalse(any(transit.is_rail(leg["route"]) for leg in option["legs"] if leg["kind"] == "ride"))

    def test_subway_trip_to_a_place_by_lirr_stations_is_found(self):
        result = transit.plan_trip(None, start=_clark_st(), goal_point=BELLEROSE)
        self.assertTrue(result["options"])
        last_stops = {next(leg["to"]["id"] for leg in reversed(o["legs"]) if leg["kind"] == "ride") for o in result["options"]}
        self.assertFalse(last_stops & set(transit.rail_stations()))

    def test_with_the_railroads_allowed_lirr_stations_are_still_offered(self):
        result = transit.plan_trip(_clark_st(), location=BELLEROSE, modes={transit.SUBWAY, transit.LIRR})
        self.assertTrue(result["options"])
        self.assertTrue(any(_first_stop(o) in transit.rail_stations() for o in result["options"]))

    def test_a_station_start_is_unchanged(self):
        """From a station (not a place) the start is that station and its siblings, as before."""
        start = _clark_st()
        result = transit.plan_trip("L63", start=start, modes={transit.SUBWAY, transit.LIRR})
        self.assertTrue(result["options"])
        first = result["options"][0]["legs"][0]
        self.assertIn(first["from"]["id"], transit._siblings(start))
