"""IN-06 stage 2: NYC Ferry in the timetable planner and in fares. Planned on the bundled 2017 subway
timetable (as test_routing_matrix) with the NYC Ferry test fixture moved to July 2017. The fixture's
$4.50 fare is a test value; the real fare comes from NYC Ferry's own feed."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, fares, nycferry, planner, timetable
from myapp import transit as tr

SUBWAY = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
FERRY = Path(__file__).with_name("testdata") / "nycferry_gtfs"
NY = timetable.NEW_YORK
PIER_11 = (40.70320, -74.00610)  # by Wall St/Pier 11
GREENPOINT = (40.73080, -73.96050)  # by the Greenpoint landing
WED_0750 = datetime(2017, 7, 12, 7, 50, tzinfo=NY)


def _install_fixture(start="20170101", end="20171231"):
    table = nycferry.compile_feed(FERRY, label="fixture")
    for service in table["services"].values():
        service.update(start=start, end=end)
    nycferry.reset()
    with nycferry._lock:
        nycferry._install(table)
    planner._ferry_days.clear()


class _Planner(SimpleTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(SUBWAY))

    def tearDown(self):
        nycferry.reset()
        planner._ferry_days.clear()

    def plan(self, when=WED_0750, **kw):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(buses, "current", return_value=None):
            return planner.plan_timed(location=PIER_11, goal_point=GREENPOINT, start_name="Pier 11", goal_name="Greenpoint",
                                      depart=when, live=False, table=self.table, **kw)


def ferry_legs(option):
    return [leg for leg in option["legs"] if leg["kind"] == "ride" and leg.get("mode") == "nycferry"]


class FerryPlannerTests(_Planner):
    def test_asked_for_the_ferry_gets_a_ferry_option(self):
        _install_fixture()
        result = self.plan(modes={"subway", "nycferry"})
        ferry = [o for o in result["options"] if ferry_legs(o)]
        self.assertTrue(ferry, [o["routes"] for o in result["options"]])
        leg = ferry_legs(ferry[0])[0]
        self.assertEqual((leg["from"]["name"], leg["to"]["name"]), ("Wall St/Pier 11", "Greenpoint"))
        self.assertEqual(leg["route"], "NYCF-ER")
        self.assertTrue(leg["scheduled"])
        self.assertFalse(leg.get("live"))
        self.assertIsNone(leg["from"]["id"])  # a landing, not a station page
        self.assertEqual(datetime.fromtimestamp(leg["depart"], NY).strftime("%H:%M"), "08:00")

    def test_ferry_fare_is_its_own_ticket_outside_omny(self):
        _install_fixture()
        option = next(o for o in self.plan(modes={"subway", "nycferry"})["options"] if ferry_legs(o))
        fare = option["fare"]
        self.assertTrue(fare["nycferry"])
        self.assertEqual(ferry_legs(option)[0]["fare_paid"], 4.50)
        self.assertEqual(round(fare["total"] - fare["omny_total"], 2), 4.50)

    def test_avoid_ferry_means_no_ferry(self):
        _install_fixture()
        result = self.plan(modes={"subway", "nycferry"}, avoid=("ferry",))
        self.assertFalse(any(ferry_legs(o) for o in result["options"]))

    def test_out_of_date_ferry_timetable_is_never_used(self):
        _install_fixture(start="20160101", end="20161231")  # doesn't cover July 2017
        self.assertIsNone(planner._ferry_network(WED_0750.date()))
        result = self.plan(modes={"subway", "nycferry"})
        self.assertFalse(any(ferry_legs(o) for o in result["options"]))

    def test_no_ferry_data_changes_nothing(self):
        nycferry.reset()
        with patch.object(nycferry, "current", return_value=None):
            result = self.plan(modes={"subway", "nycferry"})
        self.assertTrue(result["options"])
        self.assertFalse(any(ferry_legs(o) for o in result["options"]))


class FerryOnlyArriveByTests(_Planner):
    """Review of #43 (Account 1): with arrive-by, a trip only the ferry makes was "no service" unless the rider
    had asked for the ferry. Every subway line excluded stands in for a ferry-only destination."""

    def plan_without_subway(self, **kw):
        lines = sorted({pattern["route"] for pattern in self.table.patterns})
        return self.plan(exclude=lines, **kw)

    def test_depart_at_finds_the_boat(self):
        _install_fixture()
        options = self.plan_without_subway()["options"]
        self.assertTrue(any(ferry_legs(o) for o in options), [o["routes"] for o in options])

    def test_arrive_by_finds_the_boat_too(self):
        _install_fixture()
        result = self.plan_without_subway(when=None, arrive_by=datetime(2017, 7, 12, 8, 40, tzinfo=NY))
        self.assertFalse(result.get("no_service"), result)
        ferry = [o for o in result["options"] if ferry_legs(o)]
        self.assertTrue(ferry, [o["routes"] for o in result["options"]])
        self.assertLessEqual(ferry[0]["arrive_at"], datetime(2017, 7, 12, 8, 40, tzinfo=NY).timestamp())
        self.assertEqual(ferry_legs(ferry[0])[0]["route"], "NYCF-ER")

    def test_without_ferry_data_arrive_by_still_says_no_service(self):
        nycferry.reset()
        result = self.plan_without_subway(when=None, arrive_by=datetime(2017, 7, 12, 8, 40, tzinfo=NY))
        self.assertFalse(result and [o for o in result.get("options", []) if ferry_legs(o)])


class FerryFareTests(SimpleTestCase):
    def ride(self, depart, route="NYCF-ER"):
        return {"kind": "ride", "mode": "nycferry", "route": route, "depart": depart, "arrive": depart + 900,
                "from": {"id": None, "name": "A"}, "to": {"id": None, "name": "B"}}

    def test_change_within_120_minutes_is_free(self):
        with patch.object(nycferry, "fares", return_value=[{"id": "1", "price": 5.0, "currency": "USD"}]):
            legs = [self.ride(1000), self.ride(1000 + 3600, "NYCF-SB")]
            fare = fares.trip_fare(legs)
        self.assertEqual([l["fare_paid"] for l in legs], [5.0, 0.0])
        self.assertEqual((fare["total"], fare["omny_total"]), (5.0, 0.0))

    def test_after_120_minutes_a_new_ticket(self):
        with patch.object(nycferry, "fares", return_value=[{"id": "1", "price": 5.0, "currency": "USD"}]):
            legs = [self.ride(1000), self.ride(1000 + 2 * 3600 + 60, "NYCF-SB")]
            fare = fares.trip_fare(legs)
        self.assertEqual(fare["total"], 10.0)

    def test_no_published_fare_means_no_price(self):
        with patch.object(nycferry, "fares", return_value=[]):
            legs = [self.ride(1000)]
            fare = fares.trip_fare(legs)
        self.assertIsNone(legs[0]["fare_paid"])
        self.assertTrue(fare["nycferry_unpriced"])
        self.assertEqual(fare["total"], 0.0)

    def test_two_different_published_fares_means_no_price(self):
        with patch.object(nycferry, "fares", return_value=[{"price": 5.0, "currency": "USD"}, {"price": 1.5, "currency": "USD"}]):
            self.assertIsNone(fares.nycferry_price())

    def test_subway_after_the_ferry_pays_a_full_omny_fare(self):
        sub = {"kind": "ride", "route": "4", "depart": 3000, "arrive": 3600, "from": {"name": "Wall St"}, "to": {"name": "Grand Central-42 St"}}
        with patch.object(nycferry, "fares", return_value=[{"price": 5.0, "currency": "USD"}]):
            fare = fares.trip_fare([self.ride(1000), sub])
        self.assertEqual((fare["total"], fare["omny_total"]), (5.0 + fares.BASE, fares.BASE))


class TripApiModesTests(SimpleTestCase):
    def test_nycferry_mode_is_accepted_and_avoid_ferry_drops_it(self):
        seen = {}

        def fake_timed(**kw):
            seen["modes"] = kw["modes"]
            return {"options": [], "no_service": True}

        with patch.object(planner, "plan_timed", side_effect=fake_timed):
            self.client.get("/api/trip/?from=334&to=330&modes=subway,nycferry", HTTP_HOST="localhost")
            self.assertEqual(seen["modes"], {"subway", "nycferry"})
            self.client.get("/api/trip/?from=334&to=330&modes=nycferry&avoid=ferry", HTTP_HOST="localhost")
            self.assertEqual(seen["modes"], {"subway"})


class BundledFerryTests(SimpleTestCase):
    """The real data/nycferry.json.gz (built from NYC Ferry's GTFS on 23 Dec 2026)."""

    def setUp(self):
        nycferry.reset()
        planner._ferry_days.clear()

    tearDown = setUp

    def test_boats_only_and_landings_link_to_the_subway(self):
        from datetime import date

        net = nycferry.network()
        self.assertEqual(sorted(net["names"]), ["NYCF-AS", "NYCF-ER", "NYCF-RS", "NYCF-SB", "NYCF-SG"])
        found = planner._ferry_network(date(2027, 1, 12))
        self.assertIsNotNone(found)
        routes, walks = found
        self.assertTrue(all(r.mode == "nycferry" for r in routes))
        pier_11 = next(sid for sid, s in net["stations"].items() if s["name"] == "Wall St/Pier 11")
        near = {tr.station_name(sid) for sid, _m, _k in walks.get(pier_11, [])}
        self.assertTrue(near, "Wall St/Pier 11 should be a short walk from the subway")
        self.assertEqual(fares.nycferry_price(), 5.0)

    def test_after_the_published_timetable_ends_no_ferry(self):
        from datetime import date

        self.assertIsNone(planner._ferry_network(date(2028, 3, 1)))
