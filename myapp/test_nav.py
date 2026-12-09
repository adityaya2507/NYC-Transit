"""Door-to-door navigation: entrance/exit data covers every MTA entrance and picks the near one."""
import json

from django.test import SimpleTestCase

from . import transit
from .map_data import distance_km

BARCLAYS_CENTER = {"lat": 40.6826, "lon": -73.9754, "name": "Barclays Center"}


class EntranceDataTests(SimpleTestCase):
    def test_every_mta_entrance_row_was_used(self):
        # data.ny.gov returns 1,000 rows unless asked for more; the MTA lists ~2,100 entrances.
        data = json.loads(transit.EXITS_PATH.read_text())
        self.assertGreater(sum(len(v) for v in data["exits"].values()), 1900)
        self.assertGreater(len(data["complexes"]), 450)

    def test_exit_for_barclays_center_is_the_plaza_not_4th_avenue(self):
        door = transit.door("338", BARCLAYS_CENTER, entering=False)
        self.assertLess(distance_km((door["lat"], door["lon"]), (BARCLAYS_CENTER["lat"], BARCLAYS_CENTER["lon"])), 0.2)

    def test_step_free_still_uses_an_elevator(self):
        door = transit.door("338", BARCLAYS_CENTER, entering=False, step_free=True)
        self.assertEqual(door["kind"], "elevator")


from unittest.mock import patch  # noqa: E402

from . import places_api  # noqa: E402

GEOSEARCH_REVERSE = {"features": [{"geometry": {"coordinates": [-73.98658, 40.69425]},
                                   "properties": {"name": "6 METROTECH CENTER", "borough": "Brooklyn", "layer": "address"}}]}
OVERPASS_CAFES = {"elements": [
    {"type": "node", "lat": 40.6950, "lon": -73.9860, "tags": {"amenity": "cafe", "name": "Near Cafe", "addr:housenumber": "1", "addr:street": "Jay St"}},
    {"type": "way", "center": {"lat": 40.6990, "lon": -73.9870}, "tags": {"amenity": "cafe", "name": "Far Cafe"}},
    {"type": "node", "lat": 40.6951, "lon": -73.9861, "tags": {"amenity": "cafe"}},  # no name: skipped
]}


class ReverseGeocodeTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        places_api._answers.clear()
        cache.clear()

    def test_address_at_a_point(self):
        with patch.object(places_api, "fetch_geosearch_reverse", return_value=GEOSEARCH_REVERSE) as nyc, \
                patch.object(places_api, "fetch_photon_reverse") as osm:
            data = self.client.get("/api/reverse/", {"lat": "40.69420", "lon": "-73.98660"}).json()
            self.client.get("/api/reverse/", {"lat": "40.69421", "lon": "-73.98661"})  # same 10 m cell: cached
        self.assertEqual(data["place"]["name"], "6 Metrotech Center")
        self.assertEqual(data["place"]["label"], "Brooklyn")
        self.assertEqual(nyc.call_count, 1)
        osm.assert_not_called()

    def test_falls_back_to_openstreetmap_and_reports_outages(self):
        photon = {"features": [{"geometry": {"coordinates": [-73.9866, 40.6943]},
                                "properties": {"name": "NYU Tandon", "street": "Jay Street", "housenumber": "6", "city": "New York"}}]}
        with patch.object(places_api, "fetch_geosearch_reverse", side_effect=OSError("down")), \
                patch.object(places_api, "fetch_photon_reverse", return_value=photon):
            self.assertEqual(self.client.get("/api/reverse/", {"lat": "40.6942", "lon": "-73.9866"}).json()["place"]["name"], "NYU Tandon")
        places_api._answers.clear()
        with patch.object(places_api, "fetch_geosearch_reverse", side_effect=OSError), \
                patch.object(places_api, "fetch_photon_reverse", side_effect=OSError):
            self.assertEqual(self.client.get("/api/reverse/", {"lat": "40.70", "lon": "-73.99"}).status_code, 503)

    def test_far_away_answers_and_bad_points(self):
        far = {"features": [{"geometry": {"coordinates": [-73.95, 40.72]}, "properties": {"name": "Elsewhere"}}]}
        with patch.object(places_api, "fetch_geosearch_reverse", return_value=far), \
                patch.object(places_api, "fetch_photon_reverse", return_value={"features": []}):
            self.assertIsNone(self.client.get("/api/reverse/", {"lat": "40.69", "lon": "-73.99"}).json()["place"])
        self.assertEqual(self.client.get("/api/reverse/", {"lat": "51.5", "lon": "-0.12"}).status_code, 400)


class NearbyTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        places_api._answers.clear()
        cache.clear()

    def test_nearest_first_named_only_cached(self):
        with patch.object(places_api, "fetch_overpass", return_value=OVERPASS_CAFES) as fetch:
            data = self.client.get("/api/nearby/", {"lat": "40.6942", "lon": "-73.9866", "kind": "cafe"}).json()
            self.client.get("/api/nearby/", {"lat": "40.6943", "lon": "-73.9867", "kind": "cafe"})
        self.assertEqual([p["name"] for p in data["places"]], ["Near Cafe", "Far Cafe"])
        self.assertEqual(data["places"][0]["label"], "1 Jay St")
        self.assertLess(data["places"][0]["distance_m"], data["places"][1]["distance_m"])
        self.assertEqual(fetch.call_count, 1)
        self.assertIn("around:700", fetch.call_args[0][0])

    def test_bad_kind_and_outage(self):
        self.assertEqual(self.client.get("/api/nearby/", {"lat": "40.69", "lon": "-73.98", "kind": "casino"}).status_code, 400)
        with patch.object(places_api, "fetch_overpass", side_effect=OSError("busy")):
            self.assertEqual(self.client.get("/api/nearby/", {"lat": "40.69", "lon": "-73.98", "kind": "park"}).status_code, 503)


from . import geocode, spelling  # noqa: E402


class SpellingTests(SimpleTestCase):
    def test_common_typos_are_corrected(self):
        cases = {
            "Fort Tyron": "Fort Tryon", "Fort Tyron Park": "Fort Tryon Park", "Brooklyn Brige": "Brooklyn Bridge",
            "Grand Centrl": "Grand Central", "Washngton Square": "Washington Square", "Barclys Center": "Barclays Center",
            "Prospect Prak": "Prospect Park", "Yanke Stadium": "Yankee Stadium",
        }
        for typed, meant in cases.items():
            self.assertEqual(spelling.correct(typed), meant, typed)

    def test_correct_text_is_left_alone(self):
        for text in ("55 Clark Street", "Times Square", "NYU Tandon", "Central Park", "350 5th Ave"):
            self.assertIsNone(spelling.correct(text), text)


class TypoSearchTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        geocode._answers.clear()
        geocode._photon_paused_until[0] = 0
        cache.clear()

    def test_a_misspelt_place_is_found_and_the_correction_is_reported(self):
        fort_tryon = {"features": [{"geometry": {"coordinates": [-73.9319, 40.8618]},
                                    "properties": {"name": "FT TRYON PARK", "borough": "Manhattan", "layer": "venue"}}]}

        def geosearch(text):
            return fort_tryon if "tryon" in text.lower() else {"features": []}

        with patch.object(geocode, "fetch_geosearch", side_effect=geosearch), \
                patch.object(geocode, "fetch", return_value={"features": []}):
            data = self.client.get("/api/geocode/", {"q": "Fort Tyron"}).json()
        self.assertEqual(data["results"][0]["name"], "Fort Tryon Park")
        self.assertEqual(data["corrected"], "Fort Tryon")

    def test_slow_photon_doesnt_hold_up_suggestions(self):
        import time as _time
        clark = {"features": [{"geometry": {"coordinates": [-73.99333, 40.69785]},
                               "properties": {"name": "55 CLARK STREET", "borough": "Brooklyn", "layer": "address"}}]}

        def slow(_):
            _time.sleep(5)
            return {"features": []}

        with patch.object(geocode, "fetch_geosearch", return_value=clark), patch.object(geocode, "fetch", side_effect=slow):
            started = _time.time()
            data = self.client.get("/api/geocode/", {"q": "55 Clark Street"}).json()
            took = _time.time() - started
        self.assertEqual(data["results"][0]["name"], "55 Clark Street")
        self.assertLess(took, 3.5)
        self.assertGreater(geocode._photon_paused_until[0], _time.time())  # skipped for a while


class SamePlaceNamesTests(SimpleTestCase):
    """GeoSearch lists aliases at one point; keep the one that matches what was typed."""

    @staticmethod
    def features(*rows):
        return {"features": [{"geometry": {"coordinates": [lon, lat]}, "properties": {"name": n, "borough": "Manhattan", "layer": "venue"}}
                             for n, lat, lon in rows]}

    def test_central_park_is_central_park_not_the_zoo(self):
        payload = self.features(("CENTRAL PARK ZOO CENTRAL GARDEN", 40.7825, -73.9655),
                                ("6601 CENTRAL PK-NEAR CENTRAL PARK W", 40.7721, -73.9778), ("CENTRAL PARK", 40.7825, -73.9655))
        self.assertEqual(geocode.simplify_geosearch(payload, "Central Park")[0]["name"], "Central Park")

    def test_fort_rather_than_ft(self):
        payload = self.features(("FT TRYON PARK", 40.8621, -73.9323), ("FORT TRYON PARK", 40.8621, -73.9323))
        self.assertEqual([p["name"] for p in geocode.simplify_geosearch(payload, "Fort Tryon")], ["Fort Tryon Park"])


from datetime import datetime  # noqa: E402
from pathlib import Path  # noqa: E402

from . import lines, planner, timetable  # noqa: E402

BELLEROSE_ADDRESS = (40.734, -73.717)  # 84-42 250 St: over 2 km from any subway station
CLARK_ST = "334"


class FarFromTheSubwayTests(SimpleTestCase):
    def test_an_address_far_from_any_station_still_gets_a_route(self):
        table = timetable.Timetable(timetable._read(Path(__file__).parent / "testdata" / "timetable_2017.json.gz"))
        with patch("myapp.timetable.current", return_value=table):
            when = datetime(2017, 7, 12, 22, 0, tzinfo=lines.NEW_YORK)
            answer = planner.plan_timed(start=CLARK_ST, goal_point=BELLEROSE_ADDRESS, goal_name="84-42 250 Street", depart=when)
        self.assertTrue(answer["options"])
        self.assertEqual(answer["options"][0]["legs"][-1]["kind"], "walk")

    def test_nearby_stations_are_still_preferred(self):
        near_times_square = (40.7570, -73.9870)
        starts = transit._start_points(None, near_times_square)
        self.assertTrue(starts)
        self.assertTrue(all(minutes <= transit.walk_minutes(transit.START_RADIUS_KM) for _, minutes in starts))


from . import buses  # noqa: E402


class BusTripTests(SimpleTestCase):
    """Clark St -> 84-42 250 St, Bellerose: the subway to Jamaica, then the Q43/Q46 bus (not an hour's walk)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(Path(__file__).parent / "testdata" / "timetable_2017.json.gz"))
        cls.schedule = buses.current(wait_seconds=60)

    def plan(self, hour=17):
        # The test subway timetable is from 2017; the bus schedule uses the same weekday from its own dates.
        when = datetime(2017, 7, 12, hour, 0, tzinfo=lines.NEW_YORK)
        with patch("myapp.timetable.current", return_value=self.table):
            return planner.plan_timed(start=CLARK_ST, goal_point=BELLEROSE_ADDRESS, goal_name="84-42 250 Street", depart=when, live=False)

    def test_bundled_bus_schedule_loads(self):
        self.assertIsNotNone(self.schedule)
        self.assertGreater(len(self.schedule.patterns), 5000)
        self.assertTrue(any(p["route"] == "Q43" for p in self.schedule.patterns))

    def test_clark_st_to_bellerose_takes_the_subway_then_a_jamaica_bus(self):
        for hour in (8, 17, 22):
            option = self.plan(hour)["options"][0]
            rides = [leg for leg in option["legs"] if leg["kind"] == "ride"]
            buses_ridden = [leg for leg in rides if leg.get("mode") == "bus"]
            self.assertTrue(buses_ridden, f"{hour}:00 no bus")
            last = buses_ridden[-1]
            self.assertIn(last["route"], {"Q43", "Q46", "Q1", "Q36"}, hour)
            self.assertEqual(rides[0].get("mode", "subway"), "subway")
            final = option["legs"][-1]
            self.assertEqual(final["kind"], "walk")
            self.assertLess(final["minutes"], 10, hour)  # not an hour-long walk any more
            self.assertLess(option["minutes"], 130, hour)

    def test_bus_legs_look_like_subway_legs(self):
        option = self.plan()["options"][0]
        leg = next(l for l in option["legs"] if l.get("mode") == "bus")
        for key in ("route", "toward", "from", "to", "stops", "minutes", "shape", "depart", "arrive", "color", "heading"):
            self.assertIn(key, leg)
        self.assertGreater(len(leg["stops"]), 3)
        self.assertTrue(all("time" in s and s["name"] for s in leg["stops"]))
        self.assertIn(leg["heading"], {"north", "east", "south", "west"})
        self.assertIsNone(leg["from"]["id"])  # a bus stop, so walking maps treat it as a street place
        self.assertEqual(option["exits"], [])  # no subway exits when the trip ends by bus

    def test_express_buses_are_left_out(self):
        for option in self.plan()["options"]:
            for leg in option["legs"]:
                if leg.get("mode") == "bus":
                    self.assertFalse(buses.is_express(leg["route"]), leg["route"])

    def test_a_date_outside_the_bus_schedule_uses_the_same_weekday_inside_it(self):
        from datetime import date
        ref, exact = self.schedule.reference_day(date(2017, 7, 12))  # a Wednesday
        self.assertFalse(exact)
        self.assertEqual(ref.weekday(), 2)

    def test_without_bus_data_the_trip_still_works(self):
        with patch("myapp.buses.current", return_value=None):
            self.assertTrue(self.plan()["options"])


class LirrTripTests(SimpleTestCase):
    """The LIRR in the timed planner: always with modes=lirr, unasked only when it saves 10+ minutes."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(Path(__file__).parent / "testdata" / "timetable_2017.json.gz"))
        buses.current(wait_seconds=60)

    def plan(self, modes, hour=17):
        from . import lirr
        when = datetime(2017, 7, 12, hour, 0, tzinfo=lines.NEW_YORK)
        with patch("myapp.timetable.current", return_value=self.table), patch.object(timetable, "downloads_allowed", return_value=False):
            self.assertIsNotNone(lirr.current())
            return planner.plan_timed(start=CLARK_ST, goal_point=BELLEROSE_ADDRESS, goal_name="84-42 250 Street",
                                      depart=when, live=False, modes=modes)

    def test_with_the_lirr_on_bellerose_is_reached_by_the_hempstead_branch(self):
        options = self.plan({"subway", "lirr"})["options"]
        lirr_rides = [leg for o in options for leg in o["legs"] if leg["kind"] == "ride" and leg.get("mode") == "lirr"]
        self.assertTrue(lirr_rides)
        self.assertEqual(lirr_rides[0]["to"]["name"], "Bellerose")
        self.assertTrue(lirr_rides[0]["route"].startswith("LIRR-"))

    def test_unasked_the_lirr_only_appears_when_clearly_quicker(self):
        options = self.plan(None)["options"]
        best_other = min(o["arrive_at"] for o in options if not o["lirr"])
        for o in options:
            if o["lirr"]:
                self.assertLessEqual(o["arrive_at"], best_other - planner.LIRR_MIN_SAVING_SECONDS)


class BusDataFormatTests(SimpleTestCase):
    def test_packed_numbers_round_trip_and_stay_small(self):
        from array import array
        packed = buses._pack([0, 30, 90, 86400 + 600])
        self.assertEqual(list(buses._unpack(packed)), [0, 30, 90, 87000])
        schedule = buses.current(wait_seconds=60)
        p = schedule.patterns[0]
        self.assertIsInstance(p.offsets, array)
        self.assertEqual(len(p.stops), len(p.offsets))
        self.assertIn(p.stops[0], schedule.stops)
        self.assertEqual(p["route"], p.route)  # the planner may read patterns either way


from . import bustime  # noqa: E402


class LiveBusTimeTests(SimpleTestCase):
    """MTA Bus Time: used when MTA_BUS_TIME_KEY is set; otherwise the schedule stays and nothing breaks."""

    def setUp(self):
        bustime._cache.clear()

    @staticmethod
    def siri(*visits):
        return {"Siri": {"ServiceDelivery": {"StopMonitoringDelivery": [{"MonitoredStopVisit": [
            {"MonitoredVehicleJourney": {"PublishedLineName": [route], "DestinationName": [toward],
                                         "MonitoredCall": {"ExpectedArrivalTime": at.isoformat(),
                                                           "Extensions": {"Distances": {"StopsFromCall": 2, "PresentableDistance": "2 stops away"}}}}}
            for route, toward, at in visits]}]}}}

    def test_without_a_key_it_says_so_and_calls_nothing(self):
        with patch.dict("os.environ", {"MTA_BUS_TIME_KEY": ""}), patch.object(bustime, "fetch_stop") as fetch:
            data = self.client.get("/api/bus-arrivals/", {"stop": "503094", "route": "Q43"}).json()
        self.assertFalse(data["live"])
        fetch.assert_not_called()

    def test_minutes_for_the_route_asked_for(self):
        from datetime import datetime, timedelta, timezone
        now = datetime.now(timezone.utc)
        payload = self.siri(("Q43", "Floral Park", now + timedelta(minutes=4)), ("Q1", "Bellerose", now + timedelta(minutes=2)),
                            ("Q43", "Floral Park", now + timedelta(minutes=12, seconds=20)))
        with patch.dict("os.environ", {"MTA_BUS_TIME_KEY": "test"}), patch.object(bustime, "fetch_stop", return_value=payload) as fetch:
            data = self.client.get("/api/bus-arrivals/", {"stop": "503094", "route": "Q43"}).json()
            self.client.get("/api/bus-arrivals/", {"stop": "503094", "route": "Q43"})
        self.assertTrue(data["live"])
        self.assertEqual(data["minutes"], [4, 12])
        self.assertEqual(data["next"]["proximity"], "2 stops away")
        self.assertEqual(fetch.call_count, 1)  # cached for 30 s

    def test_bad_stop_and_outage(self):
        self.assertEqual(self.client.get("/api/bus-arrivals/", {"stop": "x"}).status_code, 400)
        with patch.dict("os.environ", {"MTA_BUS_TIME_KEY": "test"}), patch.object(bustime, "fetch_stop", side_effect=OSError("down")):
            self.assertEqual(self.client.get("/api/bus-arrivals/", {"stop": "1"}).status_code, 503)
