"""Rebuild data/mnr.json.gz (Metro-North network and timetable) from the MTA's Metro-North GTFS.

    python manage.py build_mnr_data
"""
from django.core.management.base import BaseCommand

from myapp import mnr


class Command(BaseCommand):
    help = "Download and compile the Metro-North GTFS into data/mnr.json.gz"

    def handle(self, *args, **opts):
        table = mnr.download_and_compile(mnr.BUNDLED_PATH)
        trips = sum(len(v) for p in table["patterns"] for v in p["trips"].values())
        net = table["network"]
        self.stdout.write(f"{len(table['patterns'])} Metro-North patterns, {trips} trips, {len(net['stations'])} stations, "
                          f"{len(net['names'])} lines -> {mnr.BUNDLED_PATH}")
