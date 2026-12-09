"""Rebuild data/lirr.json.gz (the fallback LIRR timetable; the server refreshes its own daily).

    python manage.py build_lirr_data
"""
from django.core.management.base import BaseCommand

from myapp import lirr


class Command(BaseCommand):
    help = "Download and compile the LIRR GTFS into data/lirr.json.gz"

    def handle(self, *args, **opts):
        table = lirr.download_and_compile(lirr.BUNDLED_PATH)
        trips = sum(len(v) for p in table["patterns"] for v in p["trips"].values())
        self.stdout.write(f"{len(table['patterns'])} LIRR patterns, {trips} trips -> {lirr.BUNDLED_PATH}")
