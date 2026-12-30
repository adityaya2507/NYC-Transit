"""Run offline via manage.py shell with PYTHONHASHSEED=0 and TIMETABLE_DOWNLOAD=0."""
import json
import random
import resource
import time
from unittest.mock import patch

from django.db import connection
from django.test.utils import CaptureQueriesContext

from myapp import buses, journey_checks as checks, planner, timetable


def offline(*args, **kwargs):
    raise AssertionError("Network access disabled")


with patch("socket.socket.connect", offline), patch("socket.getaddrinfo", offline):
    table = checks.load_timetable()
    assert buses.current(wait_seconds=60)
    cases = random.Random(49).sample(checks.cases(table), 500)
    with patch.object(timetable, "current", return_value=table):
        for index, case in enumerate(cases):
            with patch.object(planner, "_blocked_stations", return_value=(set(case.blocked), True)), CaptureQueriesContext(connection) as queries:
                start = time.perf_counter()
                answer = planner.plan_timed(live=False, **case.ask)
                ms = (time.perf_counter() - start) * 1000
            if answer is None:
                expected = case.kind.startswith("step_free") or checks._no_trip_expected(case, table)
                errors = [] if expected else ["unexpected refusal"]
            else:
                errors = checks.problems_with(case, answer) or checks._planned_work_avoidable(case, answer)
            print(json.dumps(dict(index=index, kind=case.kind, ms=round(ms, 3), queries=len(queries),
                                  refused=answer is None, errors=errors,
                                  peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)), flush=True)
