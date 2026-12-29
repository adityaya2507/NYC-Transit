"""IN-09 stage 2: Citi Bike door to door from live dock counts (network faked)."""
from unittest import mock

from django.test import SimpleTestCase

from myapp import bikeplan, citibike

NOW = 1_800_000_000
FRESH = NOW - 60


def dock(sid, name, lat, lon, bikes=5, ebikes=1, docks=10, renting=1, returning=1, reported=FRESH):
    info = {"station_id": sid, "name": name, "lat": lat, "lon": lon, "capacity": 30}
    status = {"station_id": sid, "num_bikes_available": bikes, "num_ebikes_available": ebikes, "num_docks_available": docks,
              "is_installed": 1, "is_renting": renting, "is_returning": returning, "last_reported": reported}
    return info, status


START = (40.7570, -73.9905)  # Times Sq
GOAL = (40.7400, -73.9900)  # Chelsea, about 1.9 km south


def feeds(*docks, status_error=None):
    info = {"data": {"stations": [d[0] for d in docks]}}
    status = {"data": {"stations": [d[1] for d in docks]}}

    def get(url):
        if url.endswith("station_information.json"):
            return info
        if status_error:
            raise status_error
        return status
    return mock.patch.object(citibike, "_get", get)


class BikePlanTests(SimpleTestCase):
    def setUp(self):
        citibike.reset()

    def test_walk_ride_walk_with_live_counts_and_an_estimated_ride(self):
        with feeds(dock("a", "W 42 St & 8 Ave", 40.7572, -73.9903, bikes=4, ebikes=1),
                   dock("z", "W 23 St & 8 Ave", 40.7402, -73.9902, docks=7)):
            trip = bikeplan.plan(START, GOAL, now=NOW)
        self.assertTrue(trip["ok"])
        self.assertEqual([l["kind"] for l in trip["legs"]], ["walk", "ride", "walk"])
        ride = trip["legs"][1]
        self.assertTrue(ride["estimated"] and trip["estimated"])
        self.assertTrue(8 <= ride["minutes"] <= 15, ride["minutes"])  # ~2.5 km on streets at 12 km/h
        self.assertEqual((trip["start_dock"]["bikes"], trip["start_dock"]["classic"], trip["end_dock"]["docks"]), (4, 3, 7))
        self.assertEqual(trip["start_dock"]["age_seconds"], 60)
        self.assertFalse(trip["price"]["in_total"])
        self.assertEqual(trip["price"]["single_ride"], 4.99)

    def test_skips_an_empty_dock_and_a_full_dock(self):
        with feeds(dock("a", "Empty", 40.7571, -73.9904, bikes=0),
                   dock("b", "Has bikes", 40.7580, -73.9910, bikes=2),
                   dock("y", "Full", 40.7401, -73.9901, docks=0),
                   dock("z", "Room", 40.7410, -73.9890, docks=3)):
            trip = bikeplan.plan(START, GOAL, now=NOW)
        self.assertEqual((trip["start_dock"]["name"], trip["end_dock"]["name"]), ("Has bikes", "Room"))

    def test_stale_counts_are_never_used(self):
        with feeds(dock("a", "Stale", 40.7572, -73.9903, reported=NOW - citibike.STALE_SECONDS - 1),
                   dock("z", "End", 40.7402, -73.9902)):
            trip = bikeplan.plan(START, GOAL, now=NOW)
        self.assertEqual(trip, {"ok": False, "reason": "live_status_unavailable", "checked": 1})

    def test_all_stale_at_the_end_is_no_live_status_not_full(self):
        with feeds(dock("a", "Start", 40.7572, -73.9903),
                   dock("z", "Stale end", 40.7402, -73.9902, reported=NOW - citibike.STALE_SECONDS - 1)):
            trip = bikeplan.plan(START, GOAL, now=NOW)
        self.assertEqual(trip, {"ok": False, "reason": "live_status_unavailable", "checked": 1})

    def test_one_fresh_empty_dock_beside_stale_ones_is_still_no_bikes(self):
        with feeds(dock("a", "Stale", 40.7572, -73.9903, reported=NOW - citibike.STALE_SECONDS - 1),
                   dock("b", "Fresh but empty", 40.7575, -73.9906, bikes=0, ebikes=0),
                   dock("z", "End", 40.7402, -73.9902)):
            trip = bikeplan.plan(START, GOAL, now=NOW)
        self.assertEqual(trip, {"ok": False, "reason": "no_bikes_near_start", "checked": 2})

    def test_not_renting_or_not_returning_docks_are_skipped(self):
        with feeds(dock("a", "Not renting", 40.7572, -73.9903, renting=0),
                   dock("z", "End", 40.7402, -73.9902)):
            self.assertEqual(bikeplan.plan(START, GOAL, now=NOW)["reason"], "no_bikes_near_start")
        citibike.reset()
        with feeds(dock("a", "Start", 40.7572, -73.9903),
                   dock("z", "Not returning", 40.7402, -73.9902, returning=0)):
            self.assertEqual(bikeplan.plan(START, GOAL, now=NOW)["reason"], "no_docks_near_end")

    def test_live_feed_down_means_no_bike_trip(self):
        with feeds(dock("a", "Start", 40.7572, -73.9903), dock("z", "End", 40.7402, -73.9902), status_error=OSError("down")):
            self.assertEqual(bikeplan.plan(START, GOAL, now=NOW), {"ok": False, "reason": "live_status_unavailable"})

    def test_a_bike_beyond_the_nearest_ten_docks_is_found(self):
        # Copilot's finding on #45 (#117): the nearest 10 docks are empty, the 11th has bikes
        docks = [dock(f"e{i}", f"Empty {i}", 40.7572 - i * 0.0001, -73.9903, bikes=0, ebikes=0) for i in range(10)]
        docks.append(dock("bike", "Has bikes", 40.7572 - 10 * 0.0001, -73.9903, bikes=3))
        docks.append(dock("z", "End", 40.7402, -73.9902, docks=3))
        with feeds(*docks):
            trip = bikeplan.plan(START, GOAL, now=NOW)
        self.assertTrue(trip["ok"], trip)
        self.assertEqual(trip["start_dock"]["id"], "bike")

    def test_a_free_dock_beyond_the_nearest_ten_is_found(self):
        docks = [dock("a", "Start", 40.7572, -73.9903)]
        docks += [dock(f"f{i}", f"Full {i}", 40.7402 + i * 0.0001, -73.9902, docks=0) for i in range(10)]
        docks.append(dock("room", "Has room", 40.7402 + 10 * 0.0001, -73.9902, docks=4))
        with feeds(*docks):
            trip = bikeplan.plan(START, GOAL, now=NOW)
        self.assertTrue(trip["ok"], trip)
        self.assertEqual(trip["end_dock"]["id"], "room")

    def test_too_short_and_too_far(self):
        self.assertEqual(bikeplan.plan(START, (40.7572, -73.9903))["reason"], "too_short")
        self.assertEqual(bikeplan.plan(START, (40.60, -73.95))["reason"], "too_far")

    def test_long_ride_reports_minutes_over_the_single_ride(self):
        far = (40.7033, -74.0170)  # Battery Park, ~6.4 km in a straight line, all in Manhattan
        with feeds(dock("a", "Start", 40.7572, -73.9903), dock("z", "End", 40.7035, -74.0168)):
            trip = bikeplan.plan(START, far, now=NOW)
        self.assertTrue(trip["ok"])
        self.assertEqual(trip["price"]["over_minutes"], max(0, trip["legs"][1]["minutes"] - 30))
        self.assertGreater(trip["price"]["over_minutes"], 0)


class BikeTripApiTests(SimpleTestCase):
    def setUp(self):
        citibike.reset()

    def test_bad_or_outside_points(self):
        self.assertEqual(self.client.get("/api/bike-trip/?from_lat=x", HTTP_HOST="localhost").status_code, 400)
        outside = "/api/bike-trip/?from_lat=40.74&from_lon=-75.5&to_lat=40.75&to_lon=-73.99"  # west of the city box
        self.assertEqual(self.client.get(outside, HTTP_HOST="localhost").status_code, 400)

    def test_answers_without_caching(self):
        with feeds(dock("a", "Start", 40.7572, -73.9903), dock("z", "End", 40.7402, -73.9902)), \
                mock.patch("time.time", return_value=NOW):
            response = self.client.get("/api/bike-trip/?from_lat=40.7570&from_lon=-73.9905&to_lat=40.7400&to_lon=-73.9900",
                                       HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertTrue(response.json()["ok"])


class AcrossWaterTests(SimpleTestCase):
    """Account 3 on #45: no straight-line bike ride across a river until there's a real bike router."""

    def setUp(self):
        citibike.reset()

    def trip(self, start, goal):
        here = dock("a", "Start dock", start[0] + 0.0003, start[1])
        there = dock("z", "End dock", goal[0] + 0.0003, goal[1])
        citibike.reset()  # each trip gets its own docks
        with feeds(here, there):
            return bikeplan.plan(start, goal, now=NOW)

    def test_the_four_river_crossings_are_not_offered(self):
        for name, start, goal in (
                ("Exchange Pl, Jersey City to Battery Park City", (40.7163, -74.0334), (40.7145, -74.0160)),
                ("Hunters Point to E 34 St", (40.7425, -73.9540), (40.7443, -73.9718)),
                ("Greenpoint to E 20 St", (40.7300, -73.9545), (40.7331, -73.9770)),
                ("Roosevelt Island to E 63 St", (40.7590, -73.9530), (40.7620, -73.9590))):
            trip = self.trip(start, goal)
            self.assertEqual((trip["ok"], trip.get("reason")), (False, "across_water"), name)
            reverse = self.trip(goal, start)
            self.assertEqual((reverse["ok"], reverse.get("reason")), (False, "across_water"), name + " (reversed)")

    def test_a_trip_on_one_piece_of_land_is_still_offered(self):
        for name, start, goal in (("Times Sq to Chelsea", START, GOAL),
                                  ("Greenpoint to Williamsburg", (40.7300, -73.9545), (40.7140, -73.9610)),
                                  ("Hoboken to Jersey City", (40.7370, -74.0300), (40.7163, -74.0334))):
            self.assertTrue(self.trip(start, goal)["ok"], name)

    def test_a_dock_across_the_water_is_not_a_walk_away(self):
        # Start on Roosevelt Island: the nearest dock with bikes is ~300 m away in Manhattan, across the channel
        start, goal = (40.7600, -73.9510), (40.7700, -73.9420)
        manhattan = dock("m", "E 61 St & York Ave", 40.7600, -73.9545)
        island = dock("r", "Roosevelt Island dock", 40.7615, -73.9495)
        end = dock("z", "North end", 40.7702, -73.9422)
        with feeds(manhattan, island, end):
            trip = bikeplan.plan(start, goal, now=NOW)
        self.assertTrue(trip["ok"])
        self.assertEqual(trip["start_dock"]["id"], "r")


class EbikePriceTests(SimpleTestCase):
    def setUp(self):
        citibike.reset()

    def test_only_e_bikes_left_drops_the_classic_price(self):
        with feeds(dock("a", "E-bikes only", 40.7572, -73.9903, bikes=3, ebikes=3),
                   dock("z", "W 23 St & 8 Ave", 40.7402, -73.9902)):
            price = bikeplan.plan(START, GOAL, now=NOW)["price"]
        self.assertTrue(price["ebike_only"])
        self.assertEqual(price["ebike_source"], bikeplan.EBIKE_PRICE_SOURCE)

    def test_classic_bikes_keep_the_price_and_e_bikes_are_mentioned(self):
        with feeds(dock("a", "Mixed", 40.7572, -73.9903, bikes=4, ebikes=1),
                   dock("z", "W 23 St & 8 Ave", 40.7402, -73.9902)):
            price = bikeplan.plan(START, GOAL, now=NOW)["price"]
        self.assertFalse(price["ebike_only"])
        self.assertTrue(price["ebikes_here"])

    def test_no_e_bike_count_is_not_called_e_bike_only(self):
        with feeds(dock("a", "Classic", 40.7572, -73.9903, bikes=4, ebikes=None),
                   dock("z", "W 23 St & 8 Ave", 40.7402, -73.9902)):
            price = bikeplan.plan(START, GOAL, now=NOW)["price"]
        self.assertFalse(price["ebike_only"] or price["ebikes_here"])
        self.assertIsNone(price["ebike_source"])
