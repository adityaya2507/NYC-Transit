"""A2-08 (R7): a broken bus schedule is refused and the last good one stays. Small made-up GTFS feeds, no downloads."""
import gzip
import io
import json
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from . import bus_data_check as check
from . import buses

STOPS = [("S1", "Main St", 40.70, -73.90), ("S2", "Oak Av", 40.71, -73.91), ("S3", "Elm Pl", 40.72, -73.92)]


# BUG-115: `build_bus_data` stamps a build with today's date and refuses feeds that have stopped running by then,
# so the default calendar must end far in the future. It ended 20270102 and broke two tests at 00:00 UTC on 2 Jan 2027.
FIXTURE_END = "20991231"


def feed(key, stops=STOPS, calendar=("20261201", FIXTURE_END), routes=None, trips=4, extra_route=None,
         calendar_dates=()):
    """A tiny GTFS zip for one feed: one route, `trips` weekday trips over three stops."""
    route = f"{key.upper()}1"
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("routes.txt", "route_id,route_short_name,route_long_name,route_color\n"
                   + "".join(f"{r},{r},Line {r},0000FF\n" for r in (routes or [route])))
        z.writestr("trips.txt", "route_id,service_id,trip_id,direction_id,trip_headsign\n"
                   + "".join(f"{extra_route or route},WKD,{key}-t{i},0,Downtown\n" for i in range(trips)))
        z.writestr("stops.txt", "stop_id,stop_name,stop_lat,stop_lon\n"
                   + "".join(f"{key}{sid},{name},{lat},{lon}\n" for sid, name, lat, lon in stops))
        z.writestr("calendar.txt", "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                   f"WKD,1,1,1,1,1,0,0,{calendar[0]},{calendar[1]}\n")
        if calendar_dates:
            z.writestr("calendar_dates.txt", "service_id,date,exception_type\n"
                       + "".join(f"WKD,{d},{t}\n" for d, t in calendar_dates))
        rows = []
        for i in range(trips):
            for seq, (sid, *_rest) in enumerate(stops, start=1):
                clock = f"{6 + i:02d}:{seq * 5:02d}:00"
                rows.append(f"{key}-t{i},{clock},{clock},{key}{sid},{seq}\n")
        z.writestr("stop_times.txt", "trip_id,arrival_time,departure_time,stop_id,stop_sequence\n" + "".join(rows))
    out.seek(0)
    return zipfile.ZipFile(out)


def feeds(**overrides):
    """All six feeds; overrides[key] = a ZipFile to use instead, or None to leave that feed out."""
    out = {}
    for key in buses.FEEDS:
        zf = overrides.get(key, "default")
        if zf is None:
            continue
        out[key] = feed(key) if zf == "default" else zf
    return out


def compiled(**overrides):
    table = buses.compile_feeds(feeds(**overrides))
    table["built"] = "2026-12-27T12:00:00"
    return table


class ProblemsTests(SimpleTestCase):
    def test_a_whole_schedule_has_no_problems(self):
        self.assertEqual(check.problems(compiled()), [])

    def test_the_bundled_schedule_has_no_problems(self):
        """Run on myapp/data/bus.json.gz, so a pull request that brings in a broken schedule fails here."""
        self.assertEqual(check.problems(check.read(buses.BUNDLED_PATH)), [])

    def test_a_missing_feed(self):
        found = check.problems(compiled(si=None))
        self.assertTrue(any("feeds" in line and "expected" in line for line in found), found)

    def test_a_feed_with_no_trips(self):
        found = check.problems(compiled(q=feed("q", trips=0)))
        self.assertIn("feed q: no trips", found)

    def test_coordinates_outside_new_york(self):
        zero = [("S1", "Main St", 0, 0)] + STOPS[1:]
        swapped = [("S1", "Main St", -73.90, 40.70)] + STOPS[1:]
        for stops in (zero, swapped):
            found = check.problems(compiled(m=feed("m", stops=stops)))
            self.assertTrue(any("outside New York" in line for line in found), found)

    def test_a_calendar_that_ends_before_it_starts(self):
        found = check.problems(compiled(bx=feed("bx", calendar=("20270102", "20261201"))))
        self.assertTrue(any("after it ends" in line for line in found), found)

    def test_dates_that_are_not_dates(self):
        found = check.problems(compiled(b=feed("b", calendar=("2026-12-01", "20270102"))))
        self.assertTrue(any("service b:WKD: dates" in line for line in found), found)
        found = check.problems(compiled(b=feed("b", calendar_dates=[("20261325", "1")])))
        self.assertTrue(any("exception dates" in line for line in found), found)

    def test_a_feed_that_had_already_ended_when_it_was_built(self):
        found = check.problems(compiled(busco=feed("busco", calendar=("20261001", "20261130"))))
        self.assertTrue(any("feed busco: its buses stop running 20261130" in line for line in found), found)  # a Monday

    def test_a_feed_whose_only_service_never_runs(self):
        # Codex on #224: days "0000000" and no added dates, so no Bronx bus can run, though its trips are there
        table = compiled()
        table["services"]["bx:WKD"].update(days="0000000", add=[], remove=[])
        self.assertIn("feed bx: no service with trips runs on any day", check.problems(table))

    def test_a_service_that_runs_only_on_added_dates_is_fine(self):
        table = compiled()
        table["services"]["bx:WKD"].update(days="0000000", start="", end="", add=["20270105"], remove=[])
        self.assertEqual(check.problems(table), [])
        table["services"]["bx:WKD"]["remove"] = ["20270105"]  # ... unless that date is removed again
        self.assertIn("feed bx: no service with trips runs on any day", check.problems(table))

    def test_an_unused_future_service_does_not_hide_an_expired_one(self):
        table = compiled(m=feed("m", calendar=("20261001", "20261130")))
        table["services"]["m:FUTURE"] = {"days": "1111100", "start": "20261201", "end": "20270630", "add": [], "remove": []}
        found = check.problems(table)
        self.assertTrue(any("feed m: its buses stop running 20261130" in line for line in found), found)

    def test_containers_of_the_wrong_kind_are_listed_not_raised(self):
        table = compiled()
        table["services"], table["stops"] = [], "nope"  # Muse on #224
        self.assertEqual(check.problems(table), ["wrong kind of data for: services, stops"])

    def test_a_trip_on_a_route_the_feed_does_not_list(self):
        found = check.problems(compiled(m=feed("m", extra_route="M99")))
        self.assertTrue(any("route not in the route list" in line for line in found), found)

    def test_duplicate_stop_ids_and_broken_patterns(self):
        table = compiled()
        table["stop_ids"].append(table["stop_ids"][0])
        table["patterns"][0]["offsets"] = buses._pack([0, 600, 300])
        table["patterns"][1]["trips"] = {"nowhere:X": buses._pack([3600])}
        table["patterns"][2]["stops"] = "not base64!"
        found = check.problems(table)
        for expected in ("duplicate stop ids", "times go backwards", "unknown service nowhere:X", "unreadable stops"):
            self.assertTrue(any(expected in line for line in found), (expected, found))

    def test_trip_starts_out_of_range(self):
        table = compiled()
        sid = next(iter(table["patterns"][0]["trips"]))
        table["patterns"][0]["trips"][sid] = buses._pack([7200, 3600])
        table["patterns"][1]["trips"][next(iter(table["patterns"][1]["trips"]))] = buses._pack([49 * 3600])
        found = check.problems(table)
        self.assertEqual(sum("out of range" in line for line in found), 2, found)

    def test_not_a_table(self):
        self.assertEqual(check.problems([]), ["not a bus table"])
        self.assertTrue(check.problems({"format": 2})[0].startswith("missing parts"))


def reordered(zf):
    """The same feed with every file's rows in reverse order (stop_times: trips reversed, each trip's rows too)."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in zf.namelist():
            head, *rows = zf.read(name).decode().splitlines(True)
            if name == "stop_times.txt":
                blocks = {}
                for row in rows:
                    blocks.setdefault(row.split(",")[0], []).append(row)
                rows = [row for trip in reversed(list(blocks)) for row in reversed(blocks[trip])]
            else:
                rows.reverse()
            z.writestr(name, head + "".join(rows))
    out.seek(0)
    return zipfile.ZipFile(out)


def tied_headsigns(zf):
    """Half the trips say "Uptown", half "Downtown": a tie for the pattern's headsign."""
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name in zf.namelist():
            text = zf.read(name).decode()
            if name == "trips.txt":
                head, *rows = text.splitlines(True)
                text = head + "".join(row.replace("Downtown", "Uptown") if i % 2 else row for i, row in enumerate(rows))
            z.writestr(name, text)
    out.seek(0)
    return zipfile.ZipFile(out)


class DeterministicBuildTests(SimpleTestCase):
    """Batch B A2-4: the same feeds with their rows in another order build the same schedule."""

    @staticmethod
    def canonical(table):
        table = dict(table)
        table.pop("built")
        patterns = sorted(json.dumps(p, sort_keys=True) for p in table.pop("patterns"))
        return json.dumps(table, sort_keys=True), patterns

    def test_reordered_rows_build_the_same_schedule(self):
        base = {key: tied_headsigns(zf) for key, zf in feeds().items()}
        first = self.canonical(buses.compile_feeds(base))
        again = self.canonical(buses.compile_feeds({key: reordered(zf) for key, zf in base.items()}))
        self.assertEqual(first, again)

    def test_a_headsign_tie_goes_to_the_first_alphabetically(self):
        table = buses.compile_feeds({key: tied_headsigns(zf) for key, zf in feeds().items()})
        self.assertEqual({p["headsign"] for p in table["patterns"]}, {"Downtown"})


class ChangesTests(SimpleTestCase):
    def test_a_feed_that_shrank_a_lot_and_routes_that_vanished(self):
        before = compiled(q=feed("q", trips=20, routes=[f"Q{i}" for i in range(1, 41)]))
        after = compiled(q=feed("q", trips=4, routes=["Q1"]))
        found = check.changes(after, before)
        self.assertTrue(any("feed q: 4 trip starts, down from 20" in line for line in found), found)
        self.assertTrue(any("routes gone" in line for line in found), found)

    def test_the_same_schedule_again_changes_nothing(self):
        self.assertEqual(check.changes(compiled(), compiled()), [])
        self.assertEqual(check.changes(compiled(), None), [])


class CommandTests(SimpleTestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.out = self.dir / "bus.json.gz"

    def write_feeds(self, **overrides):
        folder = self.dir / "feeds"
        folder.mkdir(exist_ok=True)
        for key, zf in feeds(**overrides).items():
            with zipfile.ZipFile(folder / f"{key}.zip", "w") as z:
                for name in zf.namelist():
                    z.writestr(name, zf.read(name))
        return folder

    def build(self, folder):
        err = io.StringIO()
        call_command("build_bus_data", dir=str(folder), out=str(self.out), stdout=io.StringIO(), stderr=err)
        return err.getvalue()

    def test_a_broken_build_leaves_the_last_good_file(self):
        self.build(self.write_feeds())
        good = self.out.read_bytes()
        broken = self.write_feeds(m=feed("m", stops=[("S1", "Main St", 0, 0)] + STOPS[1:]))
        with self.assertRaises(CommandError) as raised:
            self.build(broken)
        self.assertIn("was left as it was", str(raised.exception))
        self.assertEqual(self.out.read_bytes(), good)

    def test_a_big_drop_is_a_warning_when_building_and_a_failure_when_checking(self):
        self.build(self.write_feeds(q=feed("q", trips=20)))
        old = self.dir / "old.json.gz"
        old.write_bytes(self.out.read_bytes())
        warnings = self.build(self.write_feeds(q=feed("q", trips=4)))
        self.assertIn("warning (review before merging): feed q", warnings)
        with self.assertRaises(CommandError):
            call_command("build_bus_data", check=str(self.out), against=str(old), stdout=io.StringIO(), stderr=io.StringIO())
        call_command("build_bus_data", check=str(self.out), stdout=io.StringIO(), stderr=io.StringIO())  # fine alone

    def test_the_fixture_calendar_is_not_about_to_expire(self):
        # BUG-115: fail loudly a year ahead instead of turning every PR red on the day the fixture runs out
        from datetime import date, datetime, timedelta
        end = datetime.strptime(FIXTURE_END, "%Y%m%d").date()
        self.assertGreater(end, date.today() + timedelta(days=365), "move FIXTURE_END further into the future")

    def test_the_command_keeps_djangos_system_check(self):
        # `manage.py build_bus_data --check` runs Django's own Command.check first; overriding it broke the command
        from django.core.management.base import BaseCommand
        from myapp.management.commands.build_bus_data import Command
        self.assertIs(Command.check, BaseCommand.check)

    def test_check_refuses_a_file_that_is_not_a_schedule(self):
        garbage = self.dir / "garbage.json.gz"
        garbage.write_bytes(b"not gzip at all")
        cut = self.dir / "cut.json.gz"
        cut.write_bytes(gzip.compress(b'{"format": 2, "patterns": [')[:-4])
        for path in (garbage, cut):
            with self.assertRaises(CommandError):
                call_command("build_bus_data", check=str(path), stdout=io.StringIO(), stderr=io.StringIO())


class SaveTests(SimpleTestCase):
    """Codex on #224: a write that fails half way must leave the last good file byte for byte."""

    def test_a_failed_write_keeps_the_old_file(self):
        path = Path(tempfile.mkdtemp()) / "bus.json.gz"
        buses.save(compiled(), path)
        good = path.read_bytes()
        with patch.object(buses.json, "dump", side_effect=OSError("disk full")), self.assertRaises(OSError):
            buses.save(compiled(), path)
        self.assertEqual(path.read_bytes(), good)
        self.assertEqual([p.name for p in path.parent.iterdir()], ["bus.json.gz"])  # no temporary file left

    def test_two_writers_at_once_never_corrupt_the_file(self):
        # Codex on #224: A pauses inside json.dump, B saves a whole other table, then A finishes. With one shared
        # .tmp, A kept writing into the file B had just published, which then wasn't a readable gzip.
        import threading
        path = Path(tempfile.mkdtemp()) / "bus.json.gz"
        a_table, b_table = compiled(), compiled(q=feed("q", trips=7))
        real_dump, in_dump, release = buses.json.dump, threading.Event(), threading.Event()

        def dump(table, f, **kw):
            if table is a_table:
                in_dump.set()
                release.wait(10)
            return real_dump(table, f, **kw)
        errors = []
        with patch.object(buses.json, "dump", dump):
            a = threading.Thread(target=lambda: self.save_or(errors, a_table, path))
            a.start()
            self.assertTrue(in_dump.wait(10))
            buses.save(b_table, path)  # B publishes while A is still writing
            self.assertEqual(check.problems(check.read(path)), [])
            release.set()
            a.join(10)
        self.assertEqual(errors, [])
        self.assertEqual(check.problems(check.read(path)), [])  # still a whole, readable schedule
        self.assertEqual(check.trip_starts(check.read(path)), check.trip_starts(a_table))  # A replaced last
        self.assertEqual([p.name for p in path.parent.iterdir()], ["bus.json.gz"])  # no temporary file left

    @staticmethod
    def save_or(errors, table, path):
        try:
            buses.save(table, path)
        except Exception as error:  # noqa: BLE001
            errors.append(error)

    def test_a_good_write_replaces_it(self):
        path = Path(tempfile.mkdtemp()) / "bus.json.gz"
        path.write_bytes(b"old")
        buses.save(compiled(), path)
        self.assertEqual(check.problems(check.read(path)), [])


class UnreadableBundleTests(SimpleTestCase):
    """A corrupt bus.json.gz on the server: no buses (and health says why), never a crash."""

    def setUp(self):
        self.saved = dict(buses._state)
        buses._state.update({"buses": None, "loading": False, "error": None})

    def tearDown(self):
        buses._state.clear()
        buses._state.update(self.saved)

    def test_a_corrupt_bundle_means_no_buses_and_an_error_in_health(self):
        path = Path(tempfile.mkdtemp()) / "bus.json.gz"
        path.write_bytes(b"\x1f\x8b broken")
        real_load = buses.load  # its default path is bound when the module loads, so point it here
        with patch.object(buses, "BUNDLED_PATH", path), patch.object(buses, "load", lambda: real_load(path)), \
                self.assertLogs("myapp.buses", level="WARNING"):
            self.assertIsNone(buses.current(wait_seconds=10))
        status = buses.status()
        self.assertFalse(status["ready"])
        self.assertTrue(status["error"])
        self.assertIsNone(status["covers"])
