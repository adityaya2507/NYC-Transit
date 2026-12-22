"""CL-09 stage 1: the Metro-North data build (network + timetable) from a GTFS feed."""
import tempfile
from datetime import date
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from myapp import lirr, mnr, timetable
from myapp.management.commands.build_transit_data import build_lirr, build_rail

FIXTURE = Path(__file__).with_name("testdata") / "mnr_gtfs"


class MetroNorthBuildTests(SimpleTestCase):
    def setUp(self):
        self.table = mnr.compile_feed(FIXTURE, label="fixture")
        self.net = self.table["network"]

    def test_ids_never_clash_with_subway_or_lirr(self):
        self.assertEqual(sorted(self.net["names"]), ["MNR-1", "MNR-2"])
        self.assertIn("MN1", self.net["stations"])
        self.assertTrue(all(s.startswith(mnr.STATION_PREFIX) and not s.startswith(lirr.STATION_PREFIX) for s in self.net["stations"]))
        self.assertTrue(all(p["route"].startswith(mnr.ROUTE_PREFIX) for p in self.table["patterns"]))

    def test_lines_run_away_from_grand_central_whatever_direction_id_says(self):
        # The inbound Hudson trip is marked direction_id 0 like the outbound one: geography decides.
        hudson = self.net["lines"]["MNR-1"]
        self.assertEqual(len(hudson), 1)
        self.assertEqual(hudson[0]["stops"], ["MN1", "MN4", "MN9", "MN33"])
        self.assertEqual(hudson[0]["mins"], [0.0, 10.0, 30.0, 60.0])
        self.assertEqual(self.net["lines"]["MNR-2"][0]["stops"], ["MN1", "MN4", "MN56", "MN74"])

    def test_stations_carry_lines_and_step_free_flag(self):
        st = self.net["stations"]
        self.assertEqual(sorted(st["MN4"]["lines"]), ["MNR-1", "MNR-2"])
        self.assertEqual(st["MN1"]["name"], "Grand Central")
        self.assertTrue(st["MN1"]["accessible"])
        self.assertFalse(st["MN74"]["accessible"])  # wheelchair_boarding 2 = not accessible

    def test_names_and_colours_from_routes(self):
        self.assertEqual(self.net["names"]["MNR-1"], {"name": "Hudson", "color": "#009B3A"})

    def test_line_without_shapes_runs_stop_to_stop(self):
        shape = self.net["lines"]["MNR-2"][0]["shape"]
        st = self.net["stations"]
        self.assertEqual(shape[0], [st["MN1"]["lat"], st["MN1"]["lon"]])
        self.assertEqual(shape[-1], [st["MN74"]["lat"], st["MN74"]["lon"]])

    def test_timetable_keeps_both_directions_and_the_calendar(self):
        self.assertEqual(len(self.table["patterns"]), 3)
        tt = timetable.Timetable(self.table)
        self.assertTrue(tt.covers(date(2026, 12, 22)))
        self.assertFalse(tt.covers(date(2026, 12, 25)))  # removed by calendar_dates
        self.assertFalse(tt.covers(date(2026, 12, 26)))  # Saturday: weekday service only


class MetroNorthLoadTests(SimpleTestCase):
    def tearDown(self):
        mnr.reset()

    def test_no_file_means_not_ready_and_an_empty_network(self):
        mnr.reset()
        with tempfile.TemporaryDirectory() as tmp:
            self.assertIsNone(mnr.current(Path(tmp) / "missing.json.gz"))
        self.assertEqual(mnr.status()["ready"], False)

    def test_built_file_loads_and_drops_patterns_off_the_network(self):
        table = mnr.compile_feed(FIXTURE, label="fixture")
        table["patterns"].append({"route": "MNR-99", "dir": "0", "stops": ["MN1", "MN4"], "offsets": [0, 600],
                                  "headsign": "", "trips": {"WK": [43200]}})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mnr.json.gz"
            timetable.save(table, path)
            mnr.reset()
            self.assertIsNotNone(mnr.current(path))
        status = mnr.status()
        self.assertEqual((status["ready"], status["patterns"], status["stations"]), (True, 3, 6))
        self.assertIn("MN74", mnr.network()["stations"])

    def test_a_corrupt_file_is_reported_not_raised(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mnr.json.gz"
            path.write_bytes(b"not gzip")
            mnr.reset()
            self.assertIsNone(mnr.current(path))
        self.assertTrue(mnr.status()["error"])

    def test_an_empty_feed_is_not_saved(self):
        empty = {"built": "x", "source": "", "services": {}, "patterns": [], "network": {}}
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(mnr, "compile_feed", return_value=empty), \
                mock.patch("urllib.request.urlopen") as urlopen:
            import io, zipfile
            buf = io.BytesIO()
            zipfile.ZipFile(buf, "w").close()
            urlopen.return_value.__enter__.return_value.read.return_value = buf.getvalue()
            path = Path(tmp) / "mnr.json.gz"
            with self.assertRaises(ValueError):
                mnr.download_and_compile(path)
            self.assertFalse(path.exists())


class SharedRailBuilderTests(SimpleTestCase):
    def test_lirr_wrapper_still_uses_direction_id(self):
        # Without city_end, direction_id 1 = inbound (the LIRR convention), so the H2 trip
        # (direction_id 0 here) is kept as it runs, Croton first.
        net = build_rail(FIXTURE, "LIRR-", "L")
        starts = {p["stops"][0] for p in net["lines"]["LIRR-1"]}
        self.assertIn("L33", starts)
        self.assertEqual(set(build_lirr(FIXTURE)["names"]), {"LIRR-1", "LIRR-2"})
