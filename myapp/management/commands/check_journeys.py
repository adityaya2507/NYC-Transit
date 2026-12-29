"""Plan 2,150 representative New York journeys and check each answer makes sense, with the timetable
(myapp/journey_checks.py) and then with typical times (myapp/typical_journey_checks.py, CL-60).

    python manage.py check_journeys [--every N] [--typical | --timed]
"""
import time

from django.core.management.base import BaseCommand, CommandError

from myapp import journey_checks, typical_journey_checks


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--every", type=int, default=1, help="check only every Nth journey")
        only = parser.add_mutually_exclusive_group()
        only.add_argument("--typical", action="store_true", help="only the typical-times planner")
        only.add_argument("--timed", action="store_true", help="only the timed planner")

    def handle(self, *args, **options):
        every = max(1, options["every"])
        runs = [("timed", journey_checks.run), ("typical times", typical_journey_checks.run)]
        if options["typical"]:
            runs = runs[1:]
        elif options["timed"]:
            runs = runs[:1]
        any_wrong = False
        for label, run in runs:
            began = time.monotonic()
            step = lambda n, total: n % 100 == 0 and self.stdout.write(f"{label}: {n}/{total}")
            checked, wrong, refused = run(every=every, progress=step)
            for case, problems in wrong:
                self.stdout.write(f"WRONG ({label}) {case}: {'; '.join(problems)}")
            for case in refused:
                self.stdout.write(f"no route accepted ({label}; a step-free trip with elevators out, or an end in open water): {case}")
            self.stdout.write(f"{label}: {checked} journeys, {len(wrong)} wrong, {len(refused)} step-free trips refused, "
                              f"{time.monotonic() - began:.0f} s")
            any_wrong = any_wrong or bool(wrong)
        if any_wrong:
            raise CommandError("Some journeys don't make sense.")
