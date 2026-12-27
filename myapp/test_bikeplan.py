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
        self.assertEqual(trip, {"ok": False, "reason": "no_bikes_near_start", "checked": 1})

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
        far = (40.6860, -73.9780)  # Fort Greene, ~8 km
        with feeds(dock("a", "Start", 40.7572, -73.9903), dock("z", "End", 40.6862, -73.9782)):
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
