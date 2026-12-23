"""IN-06 stage 1: the NYC Ferry data build (network, timetable, published fares) from a GTFS feed.
The fixture's fare is a test value, not NYC Ferry's real price."""
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from myapp import lirr, mnr, nycferry, timetable

FIXTURE = Path(__file__).with_name("testdata") / "nycferry_gtfs"


class NycFerryBuildTests(SimpleTestCase):
    def setUp(self):
        self.table = nycferry.compile_feed(FIXTURE, label="fixture")
        self.net = self.table["network"]

    def test_ids_never_clash_with_other_modes(self):
        self.assertEqual(sorted(self.net["names"]), ["NYCF-ER", "NYCF-SB"])
        self.assertTrue(all(sid.startswith(nycferry.STATION_PREFIX) for sid in self.net["stations"]))
        self.assertNotIn(nycferry.STATION_PREFIX, (mnr.STATION_PREFIX, lirr.STATION_PREFIX))
        self.assertTrue(all(p["route"].startswith(nycferry.ROUTE_PREFIX) for p in self.table["patterns"]))

    def test_routes_run_away_from_wall_st_whatever_direction_id_says(self):
        self.assertEqual(self.net["lines"]["NYCF-ER"][0]["stops"], ["NF87", "NF20", "NF17"])
        self.assertEqual(self.net["names"]["NYCF-ER"], {"name": "East River", "color": "#00839C"})

    def test_only_readable_published_fares_are_kept(self):
        self.assertEqual(self.table["fares"], [{"id": "adult", "price": 4.5, "currency": "USD"}])

    def test_no_fare_file_means_no_fares(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(nycferry.read_fares(tmp), [])

    def test_timetable_follows_the_calendar(self):
        tt = timetable.Timetable(self.table)
        self.assertTrue(tt.covers(date(2026, 12, 22)))
        self.assertFalse(tt.covers(date(2026, 12, 26)))  # Saturday: weekday-only fixture


class NycFerryLoadTests(SimpleTestCase):
    def tearDown(self):
        nycferry.reset()

    def test_not_built_means_empty_and_no_fares(self):
        nycferry.reset()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(nycferry, "BUNDLED_PATH", Path(tmp) / "missing.json.gz"):
            self.assertIsNone(nycferry.current())
            self.assertEqual(nycferry.network()["stations"], {})
            self.assertEqual(nycferry.fares(), [])

    def test_built_file_loads_with_fares(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nycferry.json.gz"
            timetable.save(nycferry.compile_feed(FIXTURE, label="fixture"), path)
            nycferry.reset()
            self.assertIsNotNone(nycferry.current(path))
        status = nycferry.status()
        self.assertEqual((status["ready"], status["landings"], status["fares"]), (True, 4, 1))
        self.assertEqual(nycferry.fares()[0]["price"], 4.5)

    def test_a_corrupt_file_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nycferry.json.gz"
            path.write_bytes(b"nope")
            nycferry.reset()
            self.assertIsNone(nycferry.current(path))
        self.assertTrue(nycferry.status()["error"])


class ShuttleBusTests(SimpleTestCase):
    """The feed also lists NYC Ferry's free Rockaway shuttle buses (route_type 3): not boats, so left out."""

    def test_shuttle_routes_and_their_street_stops_are_left_out(self):
        table = nycferry.compile_feed(FIXTURE, label="fixture")
        self.assertNotIn("NYCF-RWS", table["network"]["names"])
        self.assertFalse(any(p["route"] == "NYCF-RWS" for p in table["patterns"]))
        self.assertFalse({"NF90", "NF91"} & set(table["network"]["stations"]))
        self.assertEqual(table["skipped"], ["Rockaway West"])
