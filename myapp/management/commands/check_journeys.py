"""Plan 560 representative New York journeys and check each answer makes sense (see myapp/journey_checks.py).

    python manage.py check_journeys [--every N]
"""
import time

from django.core.management.base import BaseCommand, CommandError

from myapp import journey_checks


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--every", type=int, default=1, help="check only every Nth journey")

    def handle(self, *args, **options):
        began = time.monotonic()
        step = lambda n, total: n % 100 == 0 and self.stdout.write(f"{n}/{total}")
        checked, wrong, refused = journey_checks.run(every=max(1, options["every"]), progress=step)
        for case, problems in wrong:
            self.stdout.write(f"WRONG {case}: {'; '.join(problems)}")
        for case in refused:
            self.stdout.write(f"no step-free way with those elevators out: {case}")
        self.stdout.write(f"{checked} journeys, {len(wrong)} wrong, {len(refused)} step-free trips refused, {time.monotonic() - began:.0f} s")
        if wrong:
            raise CommandError("Some journeys don't make sense.")
