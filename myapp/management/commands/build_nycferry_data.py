"""Rebuild data/nycferry.json.gz (NYC Ferry network, timetable and published fares) from NYC Ferry's GTFS.

    python manage.py build_nycferry_data
"""
from django.core.management.base import BaseCommand

from myapp import nycferry


class Command(BaseCommand):
    help = "Download and compile the NYC Ferry GTFS into data/nycferry.json.gz"

    def handle(self, *args, **opts):
        table = nycferry.download_and_compile(nycferry.BUNDLED_PATH)
        trips = sum(len(v) for p in table["patterns"] for v in p["trips"].values())
        net = table["network"]
        self.stdout.write(f"{len(table['patterns'])} NYC Ferry patterns, {trips} trips, {len(net['stations'])} landings, "
                          f"{len(net['names'])} routes, {len(table['fares'])} fares -> {nycferry.BUNDLED_PATH}")
        self.stdout.write(f"left out (not boats): {table.get('skipped', [])}")
