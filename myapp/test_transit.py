"""Tests for the trip planner, every-stop lists, live arrivals and smarter push alerts."""
import time
from unittest.mock import patch

from django.test import SimpleTestCase, TestCase, override_settings
from django.utils import timezone
from google.transit import gtfs_realtime_pb2

from . import arrivals, push
from .management.commands.build_transit_data import simplify
from .models import ServiceAlert
from .stations import catalog
from .transit import NORTH, SOUTH, direction_between, line_stops, lines, lirr_stations, plan_trip, rail_stations

CLARK_ST = "334"  # 2 3
STATION_191 = "300"  # 1
TIMES_SQ_1 = "317"  # 1 2 3 at Times Sq
JAY_ST = "174"  # A C F


class TransitDataTests(SimpleTestCase):
    def test_every_line_has_real_data(self):
        for route in ["1", "2", "A", "F", "L", "Q", "SI", "GS", "Z"]:
            self.assertIn(route, lines(), route)

    def test_patterns_are_consistent(self):
        stations = {s["id"] for s in catalog()["stations"]} | set(rail_stations())
        for route, patterns in lines().items():
            for p in patterns:
                self.assertEqual(len(p["stops"]), len(p["mins"]), route)
                self.assertEqual(len(p["stops"]), len(p["at"]), route)
                self.assertEqual(p["mins"][0], 0, route)
                self.assertEqual(p["mins"], sorted(p["mins"]), f"{route}: time runs backwards")
                self.assertEqual(p["at"], sorted(p["at"]), f"{route}: stops out of order along the track")
                self.assertTrue(set(p["stops"]) <= stations, route)

    def test_simplify_keeps_the_points_it_is_told_to(self):
        straight = [(40.7, -74.0 + i * 0.0001) for i in range(50)]
        kept, at = simplify(straight, always=[0, 17, 49])
        self.assertEqual(kept, [straight[0], straight[17], straight[49]])
        self.assertEqual(at, [0, 1, 2])


def lirr_id(name):
    return next(sid for sid, s in lirr_stations().items() if s["name"] == name)


class ExitsAndTransfersTests(SimpleTestCase):
    def test_same_platform_change_at_96_st(self):
        legs = plan_trip(STATION_191, start=CLARK_ST)["options"][0]["legs"]
        change = next(leg for leg in legs if leg["kind"] == "transfer")
        self.assertEqual(change["at"]["name"], "96 St")
        self.assertEqual(change["how"], "same_platform")

    def test_trip_ends_with_exits(self):
        exits = plan_trip(STATION_191, start=CLARK_ST)["options"][0]["exits"]
        self.assertTrue(exits)
        self.assertTrue(all({"kind", "corner", "streets", "lat", "lon"} <= set(e) for e in exits))

    def test_step_free_exits_are_elevators(self):
        from .transit import exits_for
        exits = exits_for(TIMES_SQ_1, step_free=True)
        self.assertTrue(exits)
        self.assertEqual({e["kind"] for e in exits}, {"elevator"})

    def test_walk_between_stations_says_inside_or_outside(self):
        for option in plan_trip(TIMES_SQ_1, start=JAY_ST)["options"]:
            for leg in option["legs"][1:]:
                if leg["kind"] == "walk":
                    self.assertIn(leg["how"], ("inside", "outside"))

    def test_api(self):
        response = self.client.get(f"/api/exits/{CLARK_ST}/", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["exits"])
        self.assertEqual(self.client.get("/api/exits/nope/", HTTP_HOST="localhost").status_code, 404)


class StepFreeTests(SimpleTestCase):
    def test_only_changes_at_stations_with_elevators(self):
        from .transit import is_step_free
        result = plan_trip(STATION_191, start=CLARK_ST, step_free=True)
        self.assertEqual(set(result["not_step_free"]), {"Clark St", "191 St"})
        for option in result["options"]:
            rides = [leg for leg in option["legs"] if leg["kind"] == "ride"]
            for leg in rides[:-1]:  # every place you get off before the end
                self.assertTrue(is_step_free(leg["to"]["id"]), leg["to"]["name"])

    def test_api_flag(self):
        response = self.client.get(f"/api/trip/?from={CLARK_ST}&to={STATION_191}&step_free=1", HTTP_HOST="localhost")
        self.assertIn("not_step_free", response.json())


class LirrTests(SimpleTestCase):
    def test_branches_and_stations(self):
        self.assertIn("LIRR-9", lines())  # Port Washington Branch
        self.assertGreater(len(lirr_stations()), 100)
        self.assertEqual(line_stops("LIRR-9")["north"], "Port Washington")

    def test_subway_only_by_default(self):
        jamaica_center = next(s["id"] for s in catalog()["stations"] if s["name"] == "Jamaica Center-Parsons/Archer")
        for option in plan_trip(jamaica_center, start=TIMES_SQ_1)["options"]:
            self.assertFalse(option["lirr"], option["routes"])
        with_lirr = plan_trip(jamaica_center, start=TIMES_SQ_1, modes={"subway", "lirr"})["options"]
        self.assertTrue(any(o["lirr"] for o in with_lirr))

    def test_lirr_only(self):
        options = plan_trip(lirr_id("Port Washington"), start=lirr_id("Penn Station"), modes={"lirr"})["options"]
        self.assertTrue(all(all(r.startswith("LIRR-") for r in o["routes"]) for o in options))

    def test_subway_to_lirr_changes_at_penn_station(self):
        best = plan_trip(lirr_id("Port Washington"), start=CLARK_ST)["options"][0]
        rides = [leg for leg in best["legs"] if leg["kind"] == "ride"]
        self.assertTrue(best["lirr"])
        self.assertEqual(rides[-1]["route"], "LIRR-9")
        self.assertEqual(rides[-1]["from"]["name"], "Penn Station")

    def test_direct_train_beats_changing(self):
        best = plan_trip(lirr_id("Long Beach"), start=lirr_id("Penn Station"))["options"][0]
        self.assertEqual(best["routes"], ["LIRR-6"])

    def test_direction(self):
        self.assertEqual(direction_between("LIRR-9", lirr_id("Penn Station"), lirr_id("Port Washington")), NORTH)
        self.assertEqual(direction_between("LIRR-9", lirr_id("Port Washington"), lirr_id("Penn Station")), SOUTH)

    def test_live_lirr_trains(self):
        now = time.time()
        penn = lirr_stations()[lirr_id("Penn Station")]
        pw_stop = lirr_stations()[lirr_id("Port Washington")]["gtfs_stop_ids"][0]
        penn_stop = penn["gtfs_stop_ids"][0]
        feed = fake_feed([("9", [(penn_stop, 300), (pw_stop, 3000)])], now)
        arrivals._cache.clear()
        with patch.object(arrivals, "fetch_feed", return_value=feed):
            data = arrivals.station_arrivals(penn, now=now)
        self.assertEqual(data["arrivals"]["N"], [{"route": "LIRR-9", "toward": "Port Washington", "minutes": 5, "at": int(now + 300)}])


class LineStopsTests(SimpleTestCase):
    def test_a_line_has_its_three_ends(self):
        data = line_stops("A")
        self.assertEqual(data["north"], "Inwood-207 St")
        towards = {b["toward"] for b in data["branches"]}
        self.assertIn("Ozone Park-Lefferts Blvd", towards)
        ids = [s["id"] for s in data["stops"]] + [s["id"] for b in data["branches"] for s in b["stops"]]
        self.assertEqual(len(ids), len(set(ids)), "a stop is listed twice")

    def test_unknown_line(self):
        self.assertIsNone(line_stops("X"))
        self.assertEqual(self.client.get("/api/line/X/", HTTP_HOST="localhost").status_code, 404)

    def test_api(self):
        response = self.client.get("/api/line/l/", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["route"], "L")


class TripPlannerTests(SimpleTestCase):
    def test_clark_st_to_191_st_takes_the_2_or_3_then_the_1(self):
        best = plan_trip(STATION_191, start=CLARK_ST)["options"][0]
        rides = [leg for leg in best["legs"] if leg["kind"] == "ride"]
        self.assertEqual(len(rides), 2)
        self.assertEqual({rides[0]["route"], *rides[0]["also"]}, {"2", "3"})
        self.assertEqual(rides[0]["direction"], NORTH)
        self.assertEqual(rides[1]["route"], "1")
        self.assertEqual(rides[0]["to"]["id"], rides[1]["from"]["id"])  # same platform change
        self.assertEqual(rides[1]["to"]["id"], STATION_191)
        self.assertTrue(30 <= best["minutes"] <= 60, best["minutes"])
        self.assertEqual(best["transfers"], 1)

    def test_ride_lists_every_stop_with_minutes(self):
        ride = next(leg for leg in plan_trip(STATION_191, start=CLARK_ST)["options"][0]["legs"] if leg["kind"] == "ride")
        self.assertEqual(ride["stops"][0]["id"], CLARK_ST)
        self.assertEqual(ride["stops"][0]["min"], 0)
        minutes = [s["min"] for s in ride["stops"]]
        self.assertEqual(minutes, sorted(minutes))
        self.assertEqual(ride["minutes"], minutes[-1])
        self.assertGreater(len(ride["shape"]), 2)

    def test_going_south(self):
        best = plan_trip(CLARK_ST, start=TIMES_SQ_1)["options"][0]
        ride = next(leg for leg in best["legs"] if leg["kind"] == "ride")
        self.assertEqual(ride["direction"], SOUTH)
        self.assertEqual(len(best["legs"]), 1)

    def test_options_are_different(self):
        options = plan_trip(TIMES_SQ_1, start=JAY_ST)["options"]
        self.assertGreaterEqual(len(options), 2)
        self.assertEqual(len({tuple(o["routes"]) for o in options}), len(options))
        self.assertIn("fastest", options[0]["labels"])
        for labelled in (True, False):  # trips that are best at something first, then by effort
            effort = [o["minutes"] + 5 * o["transfers"] for o in options[1:] if bool(o["labels"]) == labelled]
            self.assertEqual(effort, sorted(effort))

    def test_prefer_puts_that_line_first(self):
        options = plan_trip(TIMES_SQ_1, start=JAY_ST, prefer="A")["options"]
        self.assertIn("A", options[0]["routes"])

    def test_from_my_location_starts_with_a_walk(self):
        near_clark_st = (40.6976, -73.9932)
        best = plan_trip(STATION_191, location=near_clark_st)["options"][0]
        walk = best["legs"][0]
        self.assertEqual(walk["kind"], "walk")
        self.assertIsNone(walk["from"]["id"])
        self.assertEqual((walk["from"]["lat"], walk["from"]["lon"]), near_clark_st)
        self.assertIsNotNone(walk["to"]["lat"])  # so the page can open walking directions

    def test_a_couple_of_km_from_the_subway_still_works(self):
        red_hook = (40.6745, -74.0110)  # Red Hook, Brooklyn: well over 1 km from a station
        best = plan_trip(STATION_191, location=red_hook)["options"][0]
        self.assertEqual(best["legs"][0]["kind"], "walk")

    def test_far_from_the_subway(self):
        self.assertEqual(plan_trip(STATION_191, location=(41.5, -75.0))["options"], [])

    def test_same_station(self):
        self.assertEqual(plan_trip(CLARK_ST, start=CLARK_ST)["options"], [])

    def test_api(self):
        ok = self.client.get(f"/api/trip/?from={CLARK_ST}&to={STATION_191}", HTTP_HOST="localhost")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.json()["fare"], 3.0)
        self.assertEqual(ok.json()["to"]["name"], "191 St")
        self.assertEqual(self.client.get("/api/trip/?to=300", HTTP_HOST="localhost").status_code, 400)
        self.assertEqual(self.client.get("/api/trip/?from=334&to=nope", HTTP_HOST="localhost").status_code, 404)


def fake_feed(trips, now):
    """A GTFS-realtime feed: trips = [(route, [(stop_id, seconds from now), ...])]."""
    message = gtfs_realtime_pb2.FeedMessage()
    message.header.gtfs_realtime_version = "2.0"
    message.header.timestamp = int(now)
    for n, (route, stops) in enumerate(trips):
        entity = message.entity.add()
        entity.id = str(n)
        entity.trip_update.trip.route_id = route
        for stop_id, seconds in stops:
            update = entity.trip_update.stop_time_update.add()
            update.stop_id = stop_id
            update.arrival.time = int(now + seconds)
    return message.SerializeToString()


class ArrivalsTests(SimpleTestCase):
    def setUp(self):
        arrivals._cache.clear()

    def test_next_trains_each_way(self):
        now = time.time()
        feed = fake_feed([
            ("2", [("231N", 120), ("230N", 600), ("201N", 3000)]),  # northbound 2, 2 min away
            ("3", [("231N", 400), ("301N", 2000)]),
            ("3", [("231S", 60), ("257S", 1800)]),  # southbound 3
            ("2", [("231N", -300), ("201N", 2000)]),  # already left
            ("4", [("419N", 100), ("401N", 900)]),  # another station
        ], now)
        station = next(s for s in catalog()["stations"] if s["id"] == CLARK_ST)
        with patch.object(arrivals, "fetch_feed", return_value=feed) as fetch:
            data = arrivals.station_arrivals(station, now=now)
        fetch.assert_called_once_with("nyct%2Fgtfs")
        self.assertTrue(data["available"])
        north = data["arrivals"]["N"]
        self.assertEqual([(a["route"], a["minutes"]) for a in north], [("2", 2), ("3", 7)])
        self.assertEqual(north[0]["toward"], "Wakefield-241 St")
        self.assertEqual([(a["route"], a["toward"]) for a in data["arrivals"]["S"]], [("3", "New Lots Av")])

    def test_feed_is_cached(self):
        feed = fake_feed([], time.time())
        with patch.object(arrivals, "fetch_feed", return_value=feed) as fetch:
            arrivals.feed_index("nyct%2Fgtfs-l")
            arrivals.feed_index("nyct%2Fgtfs-l")
        self.assertEqual(fetch.call_count, 1)

    def test_feed_down(self):
        with patch.object(arrivals, "fetch_feed", side_effect=OSError("offline")):
            response = self.client.get(f"/api/arrivals/?station={CLARK_ST}", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.json()["available"])

    def test_unknown_station(self):
        self.assertEqual(self.client.get("/api/arrivals/?station=nope", HTTP_HOST="localhost").status_code, 404)

    def test_every_line_has_a_feed(self):
        for route in lines():
            self.assertIn(route, arrivals.FEED_FOR_ROUTE, route)


class SmarterAlertTests(TestCase):
    def test_one_line_says_why(self):
        message = push.build_message(["A"], {"A": "Delays"}, "en", {"A": "A trains are delayed because of a signal problem at 59 St."})
        self.assertEqual(message["body"], "A line: Delays\nA trains are delayed because of a signal problem at 59 St.")

    def test_long_reasons_are_cut(self):
        body = push.build_message(["A"], {"A": "Delays"}, "en", {"A": "x" * 500})["body"]
        self.assertLessEqual(len(body.split("\n")[1]), push.HEADLINE_CHARS)

    def test_no_reason_when_service_is_back_or_several_lines_changed(self):
        self.assertEqual(push.build_message(["A"], {"A": "Good Service"}, "en", {"A": "old"})["body"], "A line: Good service again")
        body = push.build_message(["A", "L"], {"A": "Delays", "L": "Delays"}, "en", {"A": "why"})["body"]
        self.assertNotIn("why", body)

    def test_headlines_come_from_active_alerts(self):
        now = timezone.now()
        ServiceAlert.objects.create(alert_id="1", alert_type="Delays", header="Signal  problem\nat 59 St", routes="A,C", start_time=now)
        ServiceAlert.objects.create(alert_id="2", alert_type="Station Notice", header="Exit closed", routes="L", start_time=now)
        found = push.headlines(now)
        self.assertEqual(found["A"], "Signal problem at 59 St")
        self.assertNotIn("L", found)

    def test_new_languages(self):
        for lang in ("bn", "ht", "ru"):
            message = push.build_message(["A"], {"A": "Delays"}, lang)
            self.assertNotEqual(message["title"], push.TEXT["en"]["title"], lang)


class StopsPageTests(SimpleTestCase):
    def test_page_and_menu_link(self):
        response = self.client.get("/stops/", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="stops-line"')
        self.assertContains(response, 'href="/stops/"')


PHOTON_SAMPLE = {"features": [
    {"geometry": {"coordinates": [-73.9866, 40.6942]}, "properties": {"name": "NYU Tandon School of Engineering", "street": "Jay Street", "housenumber": "6 MetroTech Center", "city": "New York", "district": "Brooklyn", "osm_value": "university"}},
    {"geometry": {"coordinates": [-73.9866, 40.6942]}, "properties": {"name": "NYU Tandon School of Engineering", "city": "New York"}},
    {"geometry": {"coordinates": [-0.12, 51.5]}, "properties": {"name": "Somewhere in London"}},
]}


class GeocodeTests(SimpleTestCase):
    def setUp(self):
        from . import geocode
        geocode.reset_providers()

    def test_places_in_nyc_only_and_deduplicated(self):
        from . import geocode
        with patch.object(geocode, "fetch", return_value=PHOTON_SAMPLE) as fetch, \
                patch.object(geocode, "fetch_geosearch", return_value={"features": []}):
            response = self.client.get("/api/geocode/?q=nyu tandon", HTTP_HOST="localhost")
            self.client.get("/api/geocode/?q=NYU  Tandon", HTTP_HOST="localhost")  # cached
        results = response.json()["results"]
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["name"], "NYU Tandon School of Engineering")
        self.assertEqual(results[0]["label"], "6 MetroTech Center Jay Street, Brooklyn")
        self.assertEqual(fetch.call_count, 1)

    def test_full_search_uses_nominatim(self):
        from . import geocode
        rows = [{"name": "Tandon School of Engineering", "lat": "40.6945", "lon": "-73.9865", "type": "university",
                 "address": {"house_number": "6", "road": "MetroTech Center", "suburb": "Downtown Brooklyn"}}]
        with patch.object(geocode, "fetch_full", return_value=rows) as full, patch.object(geocode, "fetch") as quick:
            results = self.client.get("/api/geocode/?q=nyu tandon&full=1", HTTP_HOST="localhost").json()["results"]
        quick.assert_not_called()
        full.assert_called_once()
        self.assertEqual(results[0]["name"], "Tandon School of Engineering")
        self.assertEqual(results[0]["label"], "6 MetroTech Center, Downtown Brooklyn")

    def test_short_queries_and_outages(self):
        from . import geocode
        self.assertEqual(self.client.get("/api/geocode/?q=ny", HTTP_HOST="localhost").json()["results"], [])
        with patch.object(geocode, "fetch", side_effect=OSError("down")), \
                patch.object(geocode, "fetch_geosearch", side_effect=OSError("down")), \
                patch.object(geocode, "fetch_full", side_effect=OSError("down")):
            response = self.client.get("/api/geocode/?q=anything", HTTP_HOST="localhost")
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json()["status"], "outage")


class SmarterRoutingTests(SimpleTestCase):
    TANDON = (40.6942, -73.9866)
    TIMES_SQUARE = (40.7580, -73.9855)

    def test_place_to_place_walks_at_both_ends(self):
        best = plan_trip(goal_point=self.TIMES_SQUARE, location=self.TANDON, goal_name="Times Square")["options"][0]
        self.assertEqual(best["legs"][0]["kind"], "walk")
        self.assertEqual(best["legs"][-1]["kind"], "walk")
        self.assertEqual(best["legs"][-1]["to"]["name"], "Times Square")
        self.assertIn("fastest", best["labels"])
        self.assertGreater(best["walk_m"], 0)
        self.assertGreater(best["stops"], 0)

    def test_exclude_a_line(self):
        for option in plan_trip(goal_point=self.TIMES_SQUARE, location=self.TANDON, exclude=["A", "F"])["options"]:
            self.assertFalse({"A", "F"} & set(option["routes"]), option["routes"])

    def test_avoids_a_delayed_line(self):
        options = plan_trip(STATION_191, start=CLARK_ST, problems={"1": "Delays"})["options"]
        calm = [o for o in options if "avoids_disruptions" in o["labels"]]
        self.assertEqual(len(calm), 1)
        self.assertNotIn("1", calm[0]["routes"])
        self.assertEqual(options[0]["disrupted"], ["1"])

    def test_never_rides_a_suspended_line_if_there_is_another_way(self):
        for option in plan_trip(STATION_191, start=CLARK_ST, problems={"1": "Suspended"})["options"]:
            self.assertNotIn("1", option["routes"])

    def test_options_are_labelled_and_different(self):
        options = plan_trip(STATION_191, start=CLARK_ST)["options"]
        self.assertGreaterEqual(len(options), 2)
        self.assertIn("fastest", options[0]["labels"])

    def test_too_far_from_the_subway(self):
        # Out at sea off the Rockaways: no station of any kind within FAR_RADIUS_KM.
        self.assertEqual(plan_trip(goal_point=(40.45, -73.80), location=self.TIMES_SQUARE)["options"], [])

    def test_jfk_terminals_reach_an_airtrain_station(self):
        # Before CL-52 the only end points near the terminals were LIRR stations, so a subway trip got
        # nothing. Now the subway ends at an AirTrain station (the API turns the last walk into the AirTrain).
        from myapp import airtrain

        options = plan_trip(goal_point=(40.6413, -73.7781), location=self.TIMES_SQUARE)["options"]
        self.assertTrue(options)
        last_rides = [next(leg for leg in reversed(o["legs"]) if leg["kind"] == "ride") for o in options]
        self.assertTrue(all(leg["to"]["name"] in airtrain.TRANSFER_STATIONS for leg in last_rides), last_rides)

    def test_api_with_points_and_exclude(self):
        url = f"/api/trip/?lat={self.TANDON[0]}&lon={self.TANDON[1]}&to_lat={self.TIMES_SQUARE[0]}&to_lon={self.TIMES_SQUARE[1]}&to_name=Times%20Square&exclude=A"
        data = self.client.get(url, HTTP_HOST="localhost").json()
        self.assertEqual(data["to"]["name"], "Times Square")
        self.assertTrue(all("A" not in o["routes"] for o in data["options"]))


@override_settings(TRUST_PROXY_HEADERS=True)  # as render.yaml sets it in production
class GeocodeRateLimitTests(SimpleTestCase):
    def test_a_fake_forwarded_header_cannot_dodge_the_limit(self):
        from django.core.cache import cache
        from django.test import RequestFactory

        from myapp import geocode

        cache.clear()
        factory = RequestFactory()
        # Render appends the real address last; the client controls everything before it.
        spoofed = [factory.get("/api/geocode/", {"q": "x"}, HTTP_X_FORWARDED_FOR=f"10.0.0.{i}, 203.0.113.7") for i in range(geocode.RATE_LIMIT + 1)]
        self.assertEqual(geocode.client_ip(spoofed[0]), "203.0.113.7")
        results = [geocode._over_limit(r) for r in spoofed]
        self.assertFalse(any(results[:-1]))
        self.assertTrue(results[-1])
        self.assertEqual(geocode.client_ip(factory.get("/", REMOTE_ADDR="198.51.100.2")), "198.51.100.2")


GEOSEARCH_SAMPLE = {"features": [
    {"geometry": {"coordinates": [-73.975263, 40.682579]}, "properties": {"name": "BARCLAY'S CENTER", "borough": "Brooklyn", "layer": "venue"}},
    {"geometry": {"coordinates": [-73.975263, 40.682579]}, "properties": {"name": "BARCLAYS CENTER NETS ARENA", "borough": "Brooklyn", "layer": "venue"}},
    {"geometry": {"coordinates": [-73.985656, 40.748441]}, "properties": {"name": "350 5 AVENUE", "borough": "Manhattan", "layer": "address"}},
]}


class AutocompleteTests(SimpleTestCase):
    """Typing an address or place: NYC GeoSearch + Photon in parallel, merged, never Nominatim."""

    def setUp(self):
        from django.core.cache import cache

        from . import geocode
        geocode.reset_providers()
        cache.clear()
        self.geocode = geocode

    def test_geosearch_aliases_collapse_and_names_read_nicely(self):
        places = self.geocode.simplify_geosearch(GEOSEARCH_SAMPLE)
        self.assertEqual([p["name"] for p in places], ["Barclay's Center", "350 5th Avenue"])
        self.assertEqual(places[0]["label"], "Brooklyn")

    def test_merged_without_duplicates_and_without_nominatim(self):
        g = self.geocode
        photon = {"features": [{"geometry": {"coordinates": [-73.9754, 40.6826]},
                                "properties": {"name": "Barclays Center", "city": "New York", "osm_value": "stadium"}}]}
        with patch.object(g, "fetch", return_value=photon), patch.object(g, "fetch_geosearch", return_value=GEOSEARCH_SAMPLE), \
                patch.object(g, "fetch_full") as nominatim:
            data = self.client.get("/api/geocode/", {"q": "barclays"}, HTTP_HOST="localhost").json()
        nominatim.assert_not_called()
        names = [p["name"] for p in data["results"]]
        self.assertEqual(names[0], "Barclays Center")  # places first for a name
        self.assertNotIn("Barclay's Center", names)  # the same arena again
        self.assertIn("350 5th Avenue", names)
        self.assertIn("NYC GeoSearch", data["source"])

    def test_addresses_first_for_a_number_and_one_provider_down_is_fine(self):
        g = self.geocode
        photon = {"features": [{"geometry": {"coordinates": [-73.99, 40.75]}, "properties": {"name": "350 Cafe", "city": "New York"}}]}
        address_only = {"features": [GEOSEARCH_SAMPLE["features"][2]]}
        with patch.object(g, "fetch", return_value=photon), patch.object(g, "fetch_geosearch", return_value=address_only):
            data = self.client.get("/api/geocode/", {"q": "350 5th"}, HTTP_HOST="localhost").json()
        self.assertEqual(data["results"][0]["name"], "350 5th Avenue")
        g.reset_providers()
        with patch.object(g, "fetch", side_effect=OSError("down")), patch.object(g, "fetch_geosearch", return_value=address_only):
            data = self.client.get("/api/geocode/", {"q": "350 5th av"}, HTTP_HOST="localhost").json()
        self.assertEqual([p["name"] for p in data["results"]], ["350 5th Avenue"])
