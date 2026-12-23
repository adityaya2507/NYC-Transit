"""CL-09 stage 2: Metro-North in the station catalog, the transfer graph, the planners and fares.

Uses the stage-1 fixture feed (testdata/mnr_gtfs) loaded as if it were data/mnr.json.gz, plus the
real subway data in data/transit.json, so the Grand Central and Harlem-125 St links are the real ones.
"""
import tempfile
import time
from datetime import date
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from myapp import arrivals, fares, mnr, planner, timetable
from myapp import transit as tr
from myapp.test_transit import fake_feed

FIXTURE = Path(__file__).with_name("testdata") / "mnr_gtfs"
WEEKDAY_IN_FIXTURE = date(2026, 12, 22)  # a Tuesday the fixture's WK service runs


def _clear_caches():
    for cached in (tr.lines, tr._stations, tr._graph):
        cached.cache_clear()


class _WithMetroNorth(SimpleTestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = Path(self.tmp.name) / "mnr.json.gz"
        timetable.save(mnr.compile_feed(FIXTURE, label="fixture"), path)
        mnr.reset()
        self.assertIsNotNone(mnr.current(path))
        _clear_caches()

    def tearDown(self):
        mnr.reset()
        _clear_caches()
        self.tmp.cleanup()


class CatalogTests(_WithMetroNorth):
    def test_stations_and_lines_join_the_network(self):
        self.assertEqual(tr.station("MN1")["name"], "Grand Central")
        self.assertIn("MNR-1", tr.lines())
        self.assertIn("MN74", tr.rail_stations())
        self.assertTrue(tr._is_rail_station("MN4"))

    def test_railroad_lines_are_told_apart_from_the_subway(self):
        self.assertTrue(tr.is_mnr("MNR-2") and tr.is_rail("MNR-2") and tr.is_rail("LIRR-1"))
        self.assertFalse(tr.is_rail("4") or tr.is_mnr("LIRR-1"))
        self.assertIsNone(tr.service_type("MNR-1", tr.NORTH, ["MN1", "MN4"]))  # no express/local claims for railroads

    def test_grand_central_and_harlem_link_to_the_lexington_av_lines(self):
        walks = tr._graph()[2]

        def linked(sid, name, line):
            return any((tr.station(b) or {}).get("name", "").startswith(name) and line in (tr.station(b) or {}).get("lines", [])
                       for b, _minutes, _inside in walks.get(sid, []))

        self.assertTrue(linked("MN1", "Grand Central-42 St", "4"))
        self.assertTrue(linked("MN4", "125 St", "4"))


class TypicalTimesPlannerTests(_WithMetroNorth):
    def test_subway_to_a_metro_north_station_changes_at_grand_central(self):
        start = next(s["id"] for s in tr.catalog()["stations"] if s["name"] == "Times Sq-42 St" and "7" in s.get("lines", []))
        result = tr.plan_trip(goal="MN74", start=start)
        self.assertTrue(result and result["options"])
        routes = result["options"][0]["routes"]
        self.assertTrue(any(tr.is_mnr(r) for r in routes), routes)
        self.assertTrue(result["options"][0]["mnr"])

    def test_without_the_railroad_mode_a_subway_trip_never_uses_metro_north(self):
        start = next(s["id"] for s in tr.catalog()["stations"] if s["name"] == "Times Sq-42 St" and "7" in s.get("lines", []))
        goal = next(s["id"] for s in tr.catalog()["stations"] if s["name"] == "125 St" and "4" in s.get("lines", []))
        result = tr.plan_trip(goal=goal, start=start, modes={tr.SUBWAY})
        for option in result["options"]:
            self.assertFalse(any(tr.is_mnr(r) for r in option["routes"]), option["routes"])


class TimetableRoutesTests(_WithMetroNorth):
    def test_the_days_trains_are_metro_north_routes(self):
        routes = planner._lirr_routes(WEEKDAY_IN_FIXTURE, mnr, "mnr")
        self.assertTrue(routes)
        self.assertTrue(all(r.mode == "mnr" and tr.is_mnr(r.route) for r in routes))

    def test_metro_north_counts_as_rail_for_the_planner(self):
        self.assertIn("mnr", planner.RAIL_MODES)


class NotBuiltTests(SimpleTestCase):
    def test_without_the_data_file_nothing_changes(self):
        mnr.reset()
        _clear_caches()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(mnr, "BUNDLED_PATH", Path(tmp) / "missing.json.gz"):
            self.assertIsNone(mnr.current())
            self._check_empty()

    def _check_empty(self):
        try:
            self.assertEqual(tr.mnr_stations(), {})
            self.assertFalse(any(tr.is_mnr(r) for r in tr.lines()))
            self.assertEqual(planner._lirr_routes(WEEKDAY_IN_FIXTURE, mnr, "mnr"), [])
        finally:
            mnr.reset()
            _clear_caches()


class FareTests(SimpleTestCase):
    MNR = {"kind": "ride", "mode": "mnr", "route": "MNR-2", "depart": 1000, "arrive": 3000,
           "from": {"name": "White Plains"}, "to": {"name": "Grand Central"}}
    SUBWAY = {"kind": "ride", "route": "4", "depart": 3300, "arrive": 3900,
              "from": {"name": "Grand Central-42 St"}, "to": {"name": "Wall St"}}

    def test_metro_north_is_its_own_ticket_with_no_price(self):
        fare = fares.trip_fare([dict(self.MNR)])
        self.assertEqual((fare["total"], fare["mnr"], fare["mnr_unpriced"]), (0.0, True, True))

    def test_the_subway_after_metro_north_pays_one_omny_fare(self):
        legs = [dict(self.MNR), dict(self.SUBWAY)]
        fare = fares.trip_fare(legs)
        self.assertEqual(fare["total"], fares.BASE)
        self.assertTrue(fare["mnr_unpriced"])
        self.assertIsNone(legs[0]["fare_paid"])  # never a made-up number
        self.assertEqual(legs[1]["fare_paid"], fares.BASE)

    def test_plain_subway_trip_is_unchanged(self):
        fare = fares.trip_fare([dict(self.SUBWAY)])
        self.assertEqual((fare["total"], fare["mnr"], fare["mnr_unpriced"]), (fares.BASE, False, False))


class BundledDataTests(SimpleTestCase):
    """The real data/mnr.json.gz checked into the repo (built from the MTA feed on 23 Dec 2026)."""

    def setUp(self):
        mnr.reset()
        _clear_caches()

    tearDown = setUp

    def test_bundled_network_has_the_six_lines_and_city_transfers(self):
        self.assertIsNotNone(mnr.current())
        self.assertEqual(sorted(tr.mnr_names()), [f"MNR-{n}" for n in range(1, 7)])
        self.assertEqual(tr.station("MN1")["name"], "Grand Central")
        walks = tr._graph()[2]
        near_gct = {(tr.station(b) or {}).get("name") for b, _m, _i in walks.get("MN1", [])}
        self.assertIn("Grand Central-42 St", near_gct)
        near_marble = {(tr.station(b) or {}).get("name") for b, _m, _i in walks.get("MN11", [])}
        self.assertIn("Marble Hill-225 St", near_marble)


class LiveDeparturesTests(SimpleTestCase):
    """Metro-North's realtime feed (mnr%2Fgtfs-mnr) uses route ids 1-6 and the static stop ids."""

    def setUp(self):
        mnr.reset()
        _clear_caches()
        arrivals._cache.clear()

    def tearDown(self):
        arrivals._cache.clear()
        mnr.reset()
        _clear_caches()

    def test_harlem_125_shows_trains_both_ways(self):
        now = time.time()
        feed = fake_feed([
            ("1", [("1", -200), ("4", 300), ("9", 700), ("11", 900)]),  # Hudson, leaving the city
            ("3", [("56", -100), ("4", 480), ("1", 1100)]),  # New Haven, toward Grand Central
        ], now)
        station = tr.station("MN4")
        with mock.patch.object(arrivals, "fetch_feed", return_value=feed) as fetch:
            data = arrivals.station_arrivals(station, now=now)
        fetch.assert_called_once_with(arrivals.MNR_FEED)
        self.assertTrue(data["available"])
        self.assertEqual([(a["route"], a["minutes"], a["toward"]) for a in data["arrivals"]["N"]], [("MNR-1", 5, "Marble Hill")])
        self.assertEqual([(a["route"], a["minutes"], a["toward"]) for a in data["arrivals"]["S"]], [("MNR-3", 8, "Grand Central")])

    def test_feed_down_is_not_shown_as_live(self):
        with mock.patch.object(arrivals, "fetch_feed", side_effect=OSError("down")):
            data = arrivals.station_arrivals(tr.station("MN1"))
        self.assertFalse(data["available"])

    def test_every_metro_north_line_has_a_feed(self):
        for route in tr.mnr_names():
            self.assertEqual(arrivals.FEED_FOR_ROUTE[route], arrivals.MNR_FEED)


class SharedStopIdTests(SimpleTestCase):
    """LIRR and Metro-North stop ids overlap ("1", "4", ...): names must come from the right railroad."""

    def test_names_are_looked_up_per_railroad(self):
        mnr.reset()
        _clear_caches()
        try:
            shared = set(arrivals._names("MN1")) & set(arrivals._names(next(iter(tr.lirr_stations()))))
            self.assertTrue(shared)  # the overlap is real in the bundled data
            stop = sorted(shared)[0]
            self.assertIn(arrivals._names("MN1")[stop], {s["name"] for s in tr.mnr_stations().values()})
            lirr_any = next(iter(tr.lirr_stations()))
            self.assertIn(arrivals._names(lirr_any)[stop], {s["name"] for s in tr.lirr_stations().values()})
        finally:
            mnr.reset()
            _clear_caches()
