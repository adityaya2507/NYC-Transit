"""CL-09 stage 1: the Metro-North data build (network + timetable) from a GTFS feed."""
import os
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


class MetroNorthShuffledFeedTests(SimpleTestCase):
    def test_stop_times_file_order_doesnt_matter(self):
        # GTFS doesn't promise stop_times.txt is in stop_sequence order: shuffle it and expect the same build.
        import random, shutil
        with tempfile.TemporaryDirectory() as tmp:
            shuffled = Path(tmp) / "feed"
            shutil.copytree(FIXTURE, shuffled)
            lines = (shuffled / "stop_times.txt").read_text().splitlines()
            body = lines[1:]
            random.Random(15).shuffle(body)
            self.assertNotEqual(body, lines[1:])
            (shuffled / "stop_times.txt").write_text("\n".join([lines[0], *body]) + "\n")
            a, b = mnr.compile_feed(FIXTURE), mnr.compile_feed(shuffled)
        self.assertEqual(a["network"], b["network"])
        key = lambda p: (p["route"], p["stops"])
        self.assertEqual(sorted(a["patterns"], key=key), sorted(b["patterns"], key=key))


def _zip_bytes(files):
    import io, zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return buf.getvalue()


class MetroNorthDownloadLimitTests(SimpleTestCase):
    def _download(self, payload, path):
        with mock.patch("urllib.request.urlopen") as urlopen:
            urlopen.return_value.__enter__.return_value.read.side_effect = lambda n=-1: payload[:n] if n >= 0 else payload
            return mnr.download_and_compile(path)

    def test_an_oversized_download_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(mnr, "MAX_DOWNLOAD_BYTES", 100):
            path = Path(tmp) / "mnr.json.gz"
            with self.assertRaisesRegex(ValueError, "over 100 bytes"):
                self._download(b"x" * 500, path)
            self.assertFalse(path.exists())

    def test_a_zip_that_unzips_too_big_is_refused_before_extracting(self):
        payload = _zip_bytes({"stop_times.txt": "0" * 10_000})
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(mnr, "MAX_EXTRACT_BYTES", 1_000), \
                mock.patch("zipfile.ZipFile.extractall") as extract:
            with self.assertRaisesRegex(ValueError, "unzips to over"):
                self._download(payload, Path(tmp) / "mnr.json.gz")
            extract.assert_not_called()


class MetroNorthLoadTests(SimpleTestCase):
    def tearDown(self):
        mnr.reset()

    def test_no_file_means_not_ready_and_an_empty_network(self):
        mnr.reset()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(mnr, "BUNDLED_PATH", Path(tmp) / "missing.json.gz"):
            self.assertIsNone(mnr.current())
            self.assertEqual(mnr.status()["ready"], False)  # status() looks at the same (missing) file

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
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(mnr, "BUNDLED_PATH", Path(tmp) / "mnr.json.gz"):
            path = Path(tmp) / "mnr.json.gz"
            path.write_bytes(b"not gzip")
            mnr.reset()
            with self.assertLogs("myapp.mnr", "WARNING") as logs:
                self.assertIsNone(mnr.current(path))
                self.assertIsNone(mnr.current(path))  # not re-read or re-logged
            self.assertEqual(len(logs.output), 1)
            self.assertTrue(mnr.status()["error"])
            timetable.save(mnr.compile_feed(FIXTURE), path)  # a new file is tried again
            os.utime(path, (1, 1))
            self.assertIsNotNone(mnr.current(path))

    def test_status_loads_the_data_itself(self):
        table = mnr.compile_feed(FIXTURE)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "mnr.json.gz"
            timetable.save(table, path)
            mnr.reset()
            with mock.patch.object(mnr, "BUNDLED_PATH", path):
                self.assertTrue(mnr.status()["ready"])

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
