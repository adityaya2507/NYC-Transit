"""python manage.py data_manifest --check | --write (A2-09): the bundled datasets' provenance manifest."""
from django.core.management.base import BaseCommand, CommandError

from myapp import data_manifest


class Command(BaseCommand):
    help = "Check (default) or rewrite myapp/data/MANIFEST.json, the bundled datasets' provenance manifest."

    def add_arguments(self, parser):
        parser.add_argument("--write", action="store_true", help="record the bundled files as they are now")
        parser.add_argument("--check", action="store_true", help="fail if a bundled file differs (the default)")

    def handle(self, *args, **options):
        if options["write"]:
            data_manifest.write()
            self.stdout.write(f"wrote {data_manifest.MANIFEST}")
            return
        found = data_manifest.problems()
        if found:
            raise CommandError("MANIFEST.json is out of date:\n" + "\n".join(f"  - {p}" for p in found)
                               + "\nIf the data change is intended: python manage.py data_manifest --write")
        self.stdout.write("MANIFEST.json matches the bundled data")
