"""Compile the subway timetable during the deploy build (D-009 option B, zero cost).

    python manage.py build_timetable

Render's free instance sleeps after 15 minutes and loses /tmp, so every wake used to download and
compile the MTA GTFS again, with trips on typical times for 1-2 minutes (BUG-36). Built here, the
file sits in data/timetable.json.gz, which is part of the deployed code and survives sleep;
timetable.ensure_loaded() reads it at once and treats it as fresh while it's under MAX_AGE_SECONDS.

A failed download must never fail the deploy: the command warns and exits 0, and the server falls back
to downloading at run time as before.
"""
from django.core.management.base import BaseCommand

from myapp import timetable


class Command(BaseCommand):
    help = "Download and compile the subway GTFS into data/timetable.json.gz (never fails the build)"

    def add_arguments(self, parser):
        parser.add_argument("--out", default=str(timetable.BUNDLED_PATH))

    def handle(self, *args, **opts):
        try:
            table = timetable.download_and_compile(opts["out"])
        except Exception as error:  # noqa: BLE001 - the deploy goes on; the server downloads at run time
            self.stderr.write(f"warning: timetable not built ({error}); the server will download it at run time")
            return
        trips = sum(len(v) for p in table["patterns"] for v in p["trips"].values())
        self.stdout.write(f"{len(table['patterns'])} timetable patterns, {trips} trips -> {opts['out']}")
