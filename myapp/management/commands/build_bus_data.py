"""Rebuild data/bus.json.gz from the MTA's bus GTFS feeds (all five boroughs + MTA Bus Company).

    python manage.py build_bus_data                 # download every feed
    python manage.py build_bus_data --dir feeds/    # or use zips already downloaded (bx.zip, b.zip, ...)
    python manage.py build_bus_data --covers myapp/data/bus.json.gz   # print "<first> <last> <days left>"
    python manage.py build_bus_data --check new.json.gz --against myapp/data/bus.json.gz   # A2-08: is it sane?

Runs in GitHub Actions (.github/workflows/bus-data.yml): the feeds are ~100 MB, too much for
Render's free server. See myapp/buses.py for the format.
"""
import io
import urllib.request
import zipfile
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from myapp import bus_data_check, buses


def download(urls):
    last = None
    for url in urls:
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "nyc-transit-hub (student project)"})
            with urllib.request.urlopen(request, timeout=180) as response:
                return zipfile.ZipFile(io.BytesIO(response.read()))
        except Exception as error:  # noqa: BLE001 - try the next mirror
            last = error
    raise CommandError(f"none of {urls} worked: {last}")


class Command(BaseCommand):
    help = "Compile the MTA bus GTFS feeds into data/bus.json.gz"

    def add_arguments(self, parser):
        parser.add_argument("--dir", help="folder with <feed>.zip files instead of downloading")
        parser.add_argument("--out", default=str(buses.BUNDLED_PATH))
        parser.add_argument("--covers", metavar="BUS_JSON_GZ",
                            help="only print the first and last day a built schedule covers, and the days left")
        parser.add_argument("--check", metavar="BUS_JSON_GZ",
                            help="only check a built schedule (A2-08): fails on any problem, or on big drops with --against")
        parser.add_argument("--against", metavar="BUS_JSON_GZ", help="with --check: the schedule it would replace")

    def covers(self, path):
        schedule = buses.load(path)
        left = buses.coverage(schedule.last)["days_left"]
        self.stdout.write(f"{schedule.first} {schedule.last} {left}")

    def check_file(self, path, against=None):  # not "check": that is Django's system-check hook
        try:
            table = bus_data_check.read(path)
        except Exception as error:  # noqa: BLE001 - not gzip, not JSON, cut short
            raise CommandError(f"{path} can't be read: {error}")
        found = bus_data_check.problems(table)
        if against and not found:
            found = bus_data_check.changes(table, bus_data_check.read(against))
        for line in found:
            self.stderr.write(line)
        if found:
            raise CommandError(f"{path}: {len(found)} problem(s)")
        self.stdout.write(f"{path}: ok, {len(table['routes'])} routes, {len(table['patterns'])} patterns, "
                          f"feeds {dict(sorted(bus_data_check.trip_starts(table).items()))}")

    def handle(self, *args, **opts):
        if opts["covers"]:
            return self.covers(opts["covers"])
        if opts["check"]:
            return self.check_file(opts["check"], opts["against"])
        feeds = {}
        for key, urls in buses.FEEDS.items():
            if opts["dir"]:
                feeds[key] = zipfile.ZipFile(Path(opts["dir"]) / f"{key}.zip")
            else:
                feeds[key] = download(urls)
            self.stdout.write(f"{key}: {len(feeds[key].namelist())} files")
        table = buses.compile_feeds(feeds)
        # A2-08: never replace the last good schedule with a broken one; big drops are flagged for the reviewer.
        found = bus_data_check.problems(table)
        if found:
            for line in found[:50]:
                self.stderr.write(line)
            raise CommandError(f"the compiled bus schedule has {len(found)} problem(s); {opts['out']} was left as it was")
        try:
            previous = bus_data_check.read(opts["out"]) if Path(opts["out"]).exists() else None
        except Exception:  # noqa: BLE001 - an unreadable old file is simply replaced
            previous = None
        for line in bus_data_check.changes(table, previous):
            self.stderr.write(f"warning (review before merging): {line}")
        buses.save(table, opts["out"])
        trips = sum(len(v) for p in table["patterns"] for v in p["trips"].values())
        self.stdout.write(f"{len(table['routes'])} routes, {len(table['stops'])} stops, {len(table['patterns'])} patterns, "
                          f"{trips} trip starts -> {opts['out']} ({Path(opts['out']).stat().st_size // 1024} KB)")
        self.covers(opts["out"])
        if buses.coverage(buses.load(opts["out"]).last)["expiring"]:
            self.stderr.write(f"warning: the MTA's feeds end within {buses.EXPIRY_WARNING_DAYS} days; "
                              "rebuild again when the next schedule is published")
