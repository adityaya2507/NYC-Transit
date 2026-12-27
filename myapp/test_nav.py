"""Door-to-door navigation: entrance/exit data covers every MTA entrance and picks the near one."""
import json

from django.test import SimpleTestCase, TestCase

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
        geocode.reset_providers()
        cache.clear()

    def test_a_misspelt_place_is_found_and_the_correction_is_reported(self):
        fort_tryon = {"features": [{"geometry": {"coordinates": [-73.9319, 40.8618]},
                                    "properties": {"name": "FT TRYON PARK", "borough": "Manhattan", "layer": "venue"}}]}

        def geosearch(text, *_):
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

        def slow(*_):
            _time.sleep(5)
            return {"features": []}

        with patch.object(geocode, "fetch_geosearch", return_value=clark), patch.object(geocode, "fetch", side_effect=slow):
            started = _time.time()
            data = self.client.get("/api/geocode/", {"q": "55 Clark Street"}).json()
            took = _time.time() - started
        self.assertEqual(data["results"][0]["name"], "55 Clark Street")
        self.assertLess(took, 3.5)
        self.assertGreater(geocode._breakers["photon"][1], _time.time())  # skipped for a while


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

    def test_an_express_bus_never_comes_alone(self):
        # IN-10: express buses may be offered ($7.25), but always beside a regular-fare way.
        options = self.plan()["options"]
        express = lambda o: any(leg.get("mode") == "bus" and buses.is_express(leg["route"]) for leg in o["legs"])
        if any(express(o) for o in options):
            self.assertTrue(any(not express(o) for o in options))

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

    def test_an_lirr_trip_always_comes_with_a_cheaper_bus_or_subway_choice(self):
        for modes in ({"subway", "lirr"}, None):
            options = self.plan(modes)["options"]
            if any(o["lirr"] for o in options):
                others = [o for o in options if not o["lirr"]]
                self.assertTrue(others, "only LIRR options shown")
                cheapest_rail = min(o["fare"]["total"] for o in options if o["lirr"])
                self.assertTrue(any(o["fare"]["total"] < cheapest_rail for o in others))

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


from . import fares  # noqa: E402


class FareTests(SimpleTestCase):
    """OMNY full fare: one free subway<->bus / bus<->bus transfer in 2 h, express step-up, no free re-entry."""

    @staticmethod
    def ride(route, mode=None, at=0):
        return {"kind": "ride", "route": route, **({"mode": mode} if mode else {}), "depart": at, "arrive": at + 600}

    def total(self, legs):
        return fares.trip_fare(legs)["total"]

    def test_subway_changes_and_one_bus_transfer_are_free(self):
        self.assertEqual(self.total([self.ride("2"), {"kind": "transfer"}, self.ride("F", at=900)]), 3.00)
        self.assertEqual(self.total([self.ride("2"), {"kind": "walk", "to_bus": True}, self.ride("Q43", "bus", at=2000)]), 3.00)
        self.assertEqual(self.total([self.ride("B63", "bus"), self.ride("B41", "bus", at=1500)]), 3.00)

    def test_a_second_transfer_or_a_late_one_is_a_new_fare(self):
        legs = [self.ride("B63", "bus"), self.ride("2", at=1000), self.ride("Q43", "bus", at=3000)]
        self.assertEqual(self.total(legs), 6.00)
        self.assertEqual([l["fare_paid"] for l in legs], [3.0, 0.0, 3.0])
        self.assertEqual(self.total([self.ride("Q43", "bus"), self.ride("F", at=3 * 3600)]), 6.00)

    def test_walking_out_of_the_subway_and_back_in_costs_again_except_the_free_pairs(self):
        out = {"kind": "walk", "how": "outside", "transfer": True, "from": {"name": "Borough Hall"}, "to": {"name": "Jay St-MetroTech"}}
        self.assertEqual(self.total([self.ride("2"), out, self.ride("A", at=900)]), 6.00)
        free = {"kind": "walk", "how": "outside", "transfer": True, "from": {"name": "Lexington Av/59 St"}, "to": {"name": "Lexington Av/63 St"}}
        self.assertEqual(self.total([self.ride("4"), free, self.ride("F", at=900)]), 3.00)

    def test_express_buses_and_the_lirr(self):
        self.assertEqual(self.total([self.ride("QM5", "bus")]), 7.25)
        self.assertEqual(self.total([self.ride("2"), self.ride("QM5", "bus", at=1500)]), 7.25)  # $3 + $4.25 step-up
        self.assertEqual(self.total([self.ride("X27", "bus"), self.ride("R", at=3000)]), 7.25)  # free after
        trip = fares.trip_fare([self.ride("2"), self.ride("LIRR-2", "lirr", at=1000), self.ride("Q46", "bus", at=3000)])
        self.assertEqual(trip["total"], 3.00)
        self.assertTrue(trip["lirr"])
        self.assertEqual(fares.trip_fare([self.ride("QM5", "bus")])["cap"], 67.00)


class LiveBusPositionTests(SimpleTestCase):
    """Live buses on the map: one fleet fetch shared by everyone, key kept server-side, stale buses dropped."""

    def setUp(self):
        bustime._fleet.update({"at": 0.0, "vehicles": [], "error": None})

    def fleet(self):
        import time as _time
        now = int(_time.time())
        return [{"id": "MTA NYCT_1", "route": "Q43", "dir": 0, "lat": 40.72, "lon": -73.75, "bearing": 90, "stop": None, "at": now - 20},
                {"id": "MTA NYCT_2", "route": "Q1", "dir": 1, "lat": 40.721, "lon": -73.751, "bearing": None, "stop": None, "at": now - 600},
                {"id": "MTA NYCT_3", "route": "B41", "dir": 1, "lat": 40.65, "lon": -73.95, "bearing": None, "stop": None, "at": now - 5}]

    def test_no_key_no_call(self):
        with patch.dict("os.environ", {"MTA_BUS_TIME_KEY": ""}), patch.object(bustime, "fetch_vehicle_positions") as fetch:
            data = self.client.get("/api/buses/", {"bbox": "-73.8,40.7,-73.7,40.75"}).json()
        self.assertFalse(data["live"])
        fetch.assert_not_called()

    def test_in_view_fresh_only_and_cached(self):
        with patch.dict("os.environ", {"MTA_BUS_TIME_KEY": "secret-key"}), \
                patch.object(bustime, "fetch_vehicle_positions", return_value=self.fleet()) as fetch:
            first = self.client.get("/api/buses/", {"bbox": "-73.8,40.7,-73.7,40.75"})
            second = self.client.get("/api/buses/", {"bbox": "-74.0,40.6,-73.9,40.7"}).json()
        data = first.json()
        self.assertEqual([b["route"] for b in data["buses"]], ["Q43"])  # Q1 is 10 minutes old; B41 out of view
        self.assertEqual([b["route"] for b in second["buses"]], ["B41"])
        self.assertEqual(fetch.call_count, 1)  # one fetch serves every visitor for 30 s
        self.assertNotIn("secret-key", first.content.decode())

    def test_bad_bbox(self):
        self.assertEqual(self.client.get("/api/buses/", {"bbox": "nonsense"}).status_code, 400)
        self.assertEqual(self.client.get("/api/buses/", {"bbox": "-75,40,-72,42"}).status_code, 400)

    def test_vehicle_details(self):
        payload = {"Siri": {"ServiceDelivery": {"VehicleMonitoringDelivery": [{"VehicleActivity": [{"MonitoredVehicleJourney": {
            "PublishedLineName": ["Q43"], "DestinationName": ["Floral Park"],
            "MonitoredCall": {"StopPointName": ["Hillside Av/Springfield Blvd"], "ExpectedArrivalTime": "2026-12-09T08:00:00-05:00"},
            "OnwardCalls": {"OnwardCall": [{"StopPointName": ["Hillside Av/226 St"]}]}}}]}]}}}
        bustime._details.clear()

        class Raw:
            def __init__(self, body): self.body = body
            def read(self, size=-1): return self.body  # bounded reads pass a size (MU-10)
            def __enter__(self): return self
            def __exit__(self, *a): return False

        import json as _json
        with patch.dict("os.environ", {"MTA_BUS_TIME_KEY": "k"}), \
                patch("urllib.request.urlopen", return_value=Raw(_json.dumps(payload).encode())):
            data = self.client.get("/api/bus/MTA_NYCT_1/").json()
        self.assertTrue(data["found"])
        self.assertEqual(data["toward"], "Floral Park")
        self.assertEqual([s["name"] for s in data["next_stops"]], ["Hillside Av/Springfield Blvd", "Hillside Av/226 St"])


class MapLayerDataTests(SimpleTestCase):
    def test_entrances_in_view(self):
        data = self.client.get("/api/entrances/", {"bbox": "-73.99,40.68,-73.97,40.69"}).json()
        self.assertTrue(data["entrances"])
        self.assertTrue(all(-73.99 <= e["lon"] <= -73.97 for e in data["entrances"]))

    def test_entrances_need_zoom(self):
        self.assertEqual(self.client.get("/api/entrances/", {"bbox": "-74.1,40.6,-73.8,40.9"}).status_code, 400)


class StatenIslandFerryTests(SimpleTestCase):
    """The ferry follows NYC DOT's published pattern and is free."""

    def test_weekday_rush_and_overnight(self):
        from datetime import date
        from myapp import ferry
        sg = ferry.departures(ferry.RUSH_FROM_ST_GEORGE, weekday=True)
        mins = [s // 60 for s in sg]
        self.assertIn(0, mins)
        self.assertIn(30, mins)  # every 30 minutes overnight
        self.assertIn(7 * 60 + 15, mins)  # every 15 minutes 7-9 AM from St. George
        self.assertEqual(sorted(mins), mins)
        weekend = [s // 60 for s in ferry.departures(ferry.RUSH_FROM_ST_GEORGE, weekday=False)]
        self.assertEqual(len(weekend), 48)
        routes = ferry.routes(date(2026, 12, 9))
        self.assertEqual({r.stops[0] for r in routes}, {ferry.ST_GEORGE, ferry.WHITEHALL})
        self.assertTrue(all(r.mode == "ferry" for r in routes))

    def test_free_and_keeps_the_transfer(self):
        from myapp.fares import trip_fare
        legs = [{"kind": "ride", "mode": "bus", "route": "S44", "depart": 0},
                {"kind": "ride", "mode": "ferry", "route": "SIF", "depart": 1800},
                {"kind": "ride", "route": "1", "depart": 4000}]
        fare = trip_fare(legs)
        self.assertEqual(fare["total"], 3.0)  # bus, free ferry, free transfer to the subway
        self.assertEqual(legs[1]["fare_paid"], 0.0)


class LirrFareTests(SimpleTestCase):
    """City LIRR trips cost the CityTicket price; Zone 1 <-> Zone 4 has its own; one ticket across a change at Jamaica."""

    def leg(self, frm, to, hour, minute=0, route="LIRR-10"):
        from datetime import datetime
        from zoneinfo import ZoneInfo
        at = int(datetime(2026, 12, 9, hour, minute, tzinfo=ZoneInfo("America/New_York")).timestamp())  # a Wednesday
        lon = {"Queens Village": -73.736, "Jamaica": -73.808, "Atlantic Terminal": -73.977, "Bellerose": -73.717}
        return {"kind": "ride", "mode": "lirr", "route": route, "depart": at, "arrive": at + 1200,
                "from": {"name": frm, "lon": lon[frm]}, "to": {"name": to, "lon": lon[to]}}

    def test_city_ticket_peak_and_off_peak(self):
        peak = fares.trip_fare([self.leg("Queens Village", "Atlantic Terminal", 8)])
        off = fares.trip_fare([self.leg("Queens Village", "Atlantic Terminal", 13)])
        self.assertEqual((peak["total"], off["total"]), (7.25, 5.25))
        self.assertFalse(peak["lirr_unpriced"])

    def test_zone_4_and_one_ticket_through_jamaica(self):
        legs = [self.leg("Bellerose", "Jamaica", 8), self.leg("Jamaica", "Atlantic Terminal", 8, 25, "LIRR-12"),
                {"kind": "ride", "route": "C", "depart": 0}]
        legs[2]["depart"] = legs[1]["arrive"] + 300
        trip = fares.trip_fare(legs)
        self.assertEqual(trip["total"], 16.50)  # $13.50 peak Zone 4 -> 1, then a full $3 subway fare (no transfer)
        self.assertEqual([leg["fare_paid"] for leg in legs], [13.50, 0.0, 3.0])

    def test_unknown_zone_says_so(self):
        # Ronkonkoma is priced from the zone chart now (test_lirr_zone_fares); a station with no zone isn't.
        leg = self.leg("Queens Village", "Atlantic Terminal", 13)
        leg["from"] = {"name": "Hillside Facility", "lon": -73.7}
        trip = fares.trip_fare([leg])
        self.assertTrue(trip["lirr_unpriced"])
        self.assertEqual(trip["total"], 0.0)


class SearchReliabilityTests(SimpleTestCase):
    """Proper names keep their capitals, Queens addresses keep their hyphen, and the answer says
    whether nothing matched or the search services were down."""

    def setUp(self):
        from django.core.cache import cache
        geocode.reset_providers()
        cache.clear()

    def test_city_capitals_become_proper_names(self):
        cases = {"NYU LANGONE HEALTH": "NYU Langone Health", "JFK AIRPORT TERMINAL 4": "JFK Airport Terminal 4",
                 "MTA HEADQUARTERS": "MTA Headquarters", "69-10 34 AVENUE": "69-10 34th Avenue",
                 "84-42 250 STREET": "84-42 250th Street", "MCDONALD'S": "McDonald's",
                 "LAGUARDIA COMMUNITY COLLEGE": "LaGuardia Community College", "EAST 111 STREET": "East 111th Street",
                 "NYU Tandon School of Engineering": "NYU Tandon School of Engineering"}
        for raw, nice in cases.items():
            self.assertEqual(geocode._nice(raw), nice, raw)

    def test_queens_address_keeps_its_hyphen_and_shows_the_neighbourhood(self):
        payload = {"features": [{"geometry": {"coordinates": [-73.8939, 40.7530]}, "properties": {
            "name": "69-10 34 AVENUE", "housenumber": "69-10", "street": "34 AVENUE", "neighbourhood": "JACKSON HEIGHTS",
            "borough": "Queens", "postalcode": "11372", "layer": "address"}}]}
        with patch.object(geocode, "fetch_geosearch", return_value=payload), patch.object(geocode, "fetch", return_value={"features": []}):
            data = self.client.get("/api/geocode/", {"q": "69-10 34th Avenue"}).json()
        top = data["results"][0]
        self.assertEqual(top["name"], "69-10 34th Avenue")
        self.assertEqual(top["label"], "Jackson Heights, Queens")
        self.assertEqual(top["category"], "address")
        self.assertEqual(data["status"], "ok")

    def test_no_match_is_not_an_outage(self):
        with patch.object(geocode, "fetch_geosearch", return_value={"features": []}), \
                patch.object(geocode, "fetch", return_value={"features": []}):
            response = self.client.get("/api/geocode/", {"q": "zzzqqq nowhere"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "no_match")

    def test_no_match_while_a_provider_is_down_says_so(self):
        with patch.object(geocode, "fetch_geosearch", side_effect=OSError("down")), \
                patch.object(geocode, "fetch", return_value={"features": []}):
            data = self.client.get("/api/geocode/", {"q": "zzzqqq nowhere"}).json()
        self.assertEqual(data["status"], "no_match_partial")
        self.assertIn("geosearch", data["degraded"])

    def test_both_down_falls_back_to_nominatim(self):
        rows = [{"name": "Apollo Theater", "lat": "40.81", "lon": "-73.95", "category": "amenity", "type": "theatre",
                 "address": {"house_number": "253", "road": "West 125th Street", "suburb": "Harlem"}}]
        with patch.object(geocode, "fetch_geosearch", side_effect=OSError("down")), \
                patch.object(geocode, "fetch", side_effect=OSError("down")), \
                patch.object(geocode, "fetch_full", return_value=rows):
            data = self.client.get("/api/geocode/", {"q": "apollo theater"}).json()
        self.assertEqual(data["results"][0]["name"], "Apollo Theater")
        self.assertEqual(data["results"][0]["category"], "theatre")

    def test_a_failing_provider_is_rested_after_repeated_failures(self):
        with patch.object(geocode, "fetch_geosearch", side_effect=OSError("down")) as nyc, \
                patch.object(geocode, "fetch", return_value={"features": []}):
            self.client.get("/api/geocode/", {"q": "first place"})
            self.client.get("/api/geocode/", {"q": "second place"})
            calls = nyc.call_count
            self.client.get("/api/geocode/", {"q": "third place"})
        self.assertEqual(nyc.call_count, calls)  # resting: not asked again

    def test_branches_of_a_chain_closest_first(self):
        def branch(lat, lon, street):
            return {"geometry": {"coordinates": [lon, lat]}, "properties": {
                "name": "Joe's Pizza", "osm_key": "amenity", "osm_value": "restaurant", "housenumber": "1", "street": street, "city": "New York"}}
        photon = {"features": [branch(40.7306, -73.9890, "Carmine Street"), branch(40.7547, -73.9870, "Broadway"),
                               branch(40.7135, -73.9612, "Bedford Avenue")]}
        with patch.object(geocode, "fetch", return_value=photon), patch.object(geocode, "fetch_geosearch", return_value={"features": []}):
            data = self.client.get("/api/geocode/", {"q": "joe's pizza", "near": "40.7140,-73.9610"}).json()
        first = data["results"][0]
        self.assertIn("Bedford Avenue", first["label"])
        self.assertEqual(first["category"], "restaurant")
        self.assertLess(first["km"], 0.2)
        self.assertEqual(len([r for r in data["results"] if r["name"] == "Joe's Pizza"]), 3)


class AdminSecurityTests(TestCase):
    """/admin/ needs a staff sign-in (checked by the server), limits password guessing and is
    never cached or indexed."""

    def setUp(self):
        from django.core.cache import cache
        cache.clear()

    def test_admin_pages_redirect_to_sign_in_and_are_not_cached(self):
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])
        self.assertEqual(response["Cache-Control"], "no-store")
        self.assertIn("noindex", response["X-Robots-Tag"])

    def test_password_guessing_is_limited(self):
        from . import middleware
        # Keep all attempts in one window even if the real clock crosses a boundary.
        # Replace the middleware's module reference only, leaving cache expiry intact.
        with patch.object(middleware, "time") as clock:
            clock.time.return_value = middleware.ADMIN_LOGIN_WINDOW_SECONDS // 2
            codes = [self.client.post("/admin/login/", {"username": "x", "password": "y"}).status_code
                     for _ in range(middleware.ADMIN_LOGIN_ATTEMPTS + 1)]
        self.assertNotIn(429, codes[:-1])
        self.assertEqual(codes[-1], 429)

    def test_admin_can_be_switched_off(self):
        from . import middleware
        guard = middleware.AdminGuardMiddleware(lambda r: None)
        guard.enabled = False
        from django.http import Http404
        from django.test import RequestFactory
        with self.assertRaises(Http404):
            guard(RequestFactory().get("/admin/"))

    def test_csp_is_enforced_by_default(self):
        response = self.client.get("/")
        self.assertIn("Content-Security-Policy", response)
        self.assertNotIn("Content-Security-Policy-Report-Only", response)
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])

    def test_push_run_needs_the_token_when_one_is_set(self):
        import os
        with patch.dict(os.environ, {"PUSH_RUN_TOKEN": "s3cret"}):
            self.assertEqual(self.client.get("/api/push/run/").status_code, 403)
            self.assertEqual(self.client.get("/api/push/run/", HTTP_X_PUSH_RUN_TOKEN="wrong").status_code, 403)


class NewJerseyIsNotNycTests(SimpleTestCase):
    def test_newark_penn_station_is_dropped(self):
        payload = {"features": [
            {"geometry": {"coordinates": [-74.1645, 40.7346]}, "properties": {"name": "Penn Station", "state": "New Jersey", "city": "Newark"}},
            {"geometry": {"coordinates": [-73.9935, 40.7506]}, "properties": {"name": "Penn Station", "state": "New York", "city": "New York"}},
        ]}
        self.assertEqual([p["lon"] for p in geocode.simplify(payload)], [-73.9935])


class RealNamesAreNotTyposTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        geocode.reset_providers()
        cache.clear()

    def test_an_exact_address_beats_the_spelling_correction(self):
        def feature(name, lat, lon):
            return {"geometry": {"coordinates": [lon, lat]}, "properties": {"name": name, "borough": "Brooklyn", "layer": "address"}}

        def geosearch(text, *_):
            if "classon" in text.lower():
                return {"features": [feature("450 CLASSON AVENUE", 40.687, -73.960)]}
            return {"features": [feature("450 CLARKSON AVENUE", 40.6557, -73.9445)]}

        with patch.object(geocode.spelling, "correct", return_value="450 Classon Avenue"), \
                patch.object(geocode, "fetch_geosearch", side_effect=geosearch), \
                patch.object(geocode, "fetch", return_value={"features": []}):
            data = self.client.get("/api/geocode/", {"q": "450 Clarkson Avenue"}).json()
        self.assertEqual(data["results"][0]["name"], "450 Clarkson Avenue")
        self.assertNotIn("corrected", data)


class AliasTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        geocode.reset_providers()
        cache.clear()

    def test_jfk_finds_the_airport_not_a_parking_lot(self):
        def photon(text, *_):
            if "Kennedy" in text:
                return {"features": [{"geometry": {"coordinates": [-73.7781, 40.6413]}, "properties": {
                    "name": "John F. Kennedy International Airport", "osm_key": "aeroway", "osm_value": "aerodrome", "state": "New York"}}]}
            return {"features": [{"geometry": {"coordinates": [-73.80, 40.67]}, "properties": {"name": "JFK Airport Employee Parking", "state": "New York"}}]}
        with patch.object(geocode, "fetch", side_effect=photon), patch.object(geocode, "fetch_geosearch", return_value={"features": []}):
            data = self.client.get("/api/geocode/", {"q": "JFK Airport"}).json()
        self.assertEqual(data["results"][0]["name"], "John F. Kennedy International Airport")
        self.assertEqual(data["results"][0]["category"], "airport")


class JuniorsIsNotAtypoTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        geocode.reset_providers()
        cache.clear()

    def test_apostrophes_dont_split_names(self):
        self.assertEqual(geocode._key_words("Junior's Restaurant"), ["juniors", "restaurant"])

    def test_a_place_with_every_typed_word_beats_a_spelling_guess(self):
        def photon(text, *_):
            if "Junius" in text:
                return {"features": [{"geometry": {"coordinates": [-73.73, 40.62]}, "properties": {"name": "Julie's Restaurant", "state": "New York"}}]}
            return {"features": [{"geometry": {"coordinates": [-73.9817, 40.6901]}, "properties": {"name": "Junior's Restaurant", "state": "New York"}}]}
        with patch.object(geocode.spelling, "correct", return_value="Junius Restaurant"), \
                patch.object(geocode, "fetch", side_effect=photon), patch.object(geocode, "fetch_geosearch", return_value={"features": []}):
            data = self.client.get("/api/geocode/", {"q": "Juniors Restaurant"}).json()
        self.assertEqual(data["results"][0]["name"], "Junior's Restaurant")
        self.assertNotIn("corrected", data)


class NameAndPlaceTests(SimpleTestCase):
    """A business typed with where it is: find the place, then the business near it."""

    def setUp(self):
        from django.core.cache import cache
        geocode.reset_providers()
        cache.clear()

    @staticmethod
    def feature(name, lat, lon, **props):
        return {"geometry": {"coordinates": [lon, lat]}, "properties": {"name": name, "state": "New York", **props}}

    def test_the_splits_found_without_a_list_of_exceptions(self):
        split = geocode.split_name_and_place
        self.assertEqual(split("Shake Shack Madison Square Park")[0], ("Shake Shack", "Madison Square Park"))
        self.assertEqual(split("MTA headquarters 2 Broadway")[0], ("MTA headquarters", "2 Broadway"))
        self.assertEqual(split("pizza near Union Square"), [("pizza", "Union Square")])
        self.assertEqual(split("Starbucks Astoria"), [("Starbucks", "Astoria")])

    def test_business_near_a_park(self):
        park = self.feature("Madison Square Park", 40.7420, -73.9880, osm_key="leisure", osm_value="park")
        near_branch = self.feature("Shake Shack", 40.7414, -73.9882, osm_key="amenity", osm_value="fast_food")
        far_branch = self.feature("Shake Shack", 40.6920, -73.9890, osm_key="amenity", osm_value="fast_food")

        def photon(text, near=None, *_):
            if text == "Madison Square Park":
                return {"features": [park]}
            if text == "Shake Shack":
                return {"features": [far_branch, near_branch]}
            return {"features": []}

        with patch.object(geocode, "fetch", side_effect=photon), patch.object(geocode, "fetch_geosearch", return_value={"features": []}), \
                patch.object(geocode.spelling, "correct", return_value=None):
            data = self.client.get("/api/geocode/", {"q": "Shake Shack Madison Square Park"}).json()
        top = data["results"][0]
        self.assertEqual(top["name"], "Shake Shack")
        self.assertAlmostEqual(top["lat"], 40.7414, places=3)
        self.assertEqual(top["near"], "Madison Square Park")

    def test_unknown_business_at_a_known_address_offers_the_address(self):
        address = {"geometry": {"coordinates": [-74.0128, 40.7043]}, "properties": {"name": "2 BROADWAY", "borough": "Manhattan", "layer": "address"}}

        def geosearch(text, *_):
            return {"features": [address]} if text == "2 Broadway" else {"features": []}

        with patch.object(geocode, "fetch_geosearch", side_effect=geosearch), patch.object(geocode, "fetch", return_value={"features": []}), \
                patch.object(geocode.spelling, "correct", return_value=None):
            data = self.client.get("/api/geocode/", {"q": "MTA headquarters 2 Broadway"}).json()
        self.assertEqual(data["results"][0]["name"], "2 Broadway")
        self.assertIn("station", data["results"][0])  # nearest subway station and distance


class PostalCodeTests(SimpleTestCase):
    def setUp(self):
        from django.core.cache import cache
        geocode.reset_providers()
        cache.clear()

    def test_a_zip_code_is_an_area_not_a_house_number(self):
        rows = [{"lat": "40.7516", "lon": "-73.8836", "address": {"suburb": "Jackson Heights", "borough": "Queens", "postcode": "11372"}}]
        with patch.object(geocode, "fetch_postal", return_value=rows) as postal, patch.object(geocode, "fetch_geosearch") as nyc:
            data = self.client.get("/api/geocode/", {"q": "11372"}).json()
        postal.assert_called_once_with("11372")
        nyc.assert_not_called()
        self.assertEqual(data["results"][0]["name"], "ZIP 11372")
        self.assertEqual(data["results"][0]["label"], "Jackson Heights")
