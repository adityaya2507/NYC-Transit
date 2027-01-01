"""Offline CX-52 planner replay. Run from repository root as documented."""
import hashlib
import json
import os
import random
import resource
import socket
import time
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

KINDS = ("depart", "overnight", "arrive_by", "weekend", "step_free", "disrupted",
         "address", "airport_jfk_to", "airport_jfk_from", "short_walk",
         "step_free_arrive_by", "planned_work")
DIGESTS = {
    "myapp/testdata/timetable_2017.json.gz": "98e268d9c299151d0c15207e701ab75f3fe48cf81a54541b6f2813425d142535",
    "myapp/data/bus.json.gz": "0e81aed2af40dca38478562379e3d9bd3f39262f17470321c1aa773d43d60bc1",
}


def select(cases):
    groups = defaultdict(list)
    for i, case in enumerate(cases):
        groups[case.kind].append((i, case))
    rng = random.Random(52)
    rows = [row for kind in KINDS for row in rng.sample(groups[kind], 25)]
    rng.shuffle(rows)
    return rows


def assess(checks, case, table, answer):
    """Match journey_checks.run, keeping expected refusals visible in the report."""
    if answer is None:
        expected = case.kind.startswith("step_free") or checks._no_trip_expected(case, table)
        return True, [] if expected else ["unexpected refusal"]
    if not answer["options"] and checks.no_station_on_foot(case):
        return True, []
    return False, checks.problems_with(case, answer) or checks._planned_work_avoidable(case, answer)


# July 2017 matrix. Both trips can still meet the deadline after losing their earliest option.
# Keep this check outside the timed call. A different itinerary may match or improve the arrival.
ARRIVAL_MARGIN = {730: 60, 735: 150}  # minimum seconds before the requested arrival


def arrival_errors(index, case, options):
    if index not in ARRIVAL_MARGIN:
        return []
    if case.kind != "step_free_arrive_by":
        raise ValueError(f"Step-free fixture changed at index {index}")
    latest = case.ask["arrive_by"].timestamp() - ARRIVAL_MARGIN[index]
    if not any(o["arrive_at"] <= latest for o in options):
        return [f"lost step-free arrival at least {ARRIVAL_MARGIN[index]}s before deadline"]
    return []


def replay():
    import django
    django.setup()
    from django.db import connection
    from django.test.utils import CaptureQueriesContext
    from myapp import buses, journey_checks as checks, planner, router, timetable

    for path, digest in DIGESTS.items():
        if hashlib.sha256(Path(path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Fixture changed: {path}")
    started = time.perf_counter()
    table = checks.load_timetable()
    if buses.current(wait_seconds=60) is None:
        raise RuntimeError("Bundled bus schedule unavailable")
    print(json.dumps(dict(load_ms=round(1000 * (time.perf_counter() - started), 2),
                          peak_kib=peak())), flush=True)
    sample = select(checks.cases(table))
    if not ARRIVAL_MARGIN.keys() <= {i for i, _ in sample}:
        raise ValueError("Missing step-free arrival fixtures")
    original = router.raptor

    def counted(*args, **kwargs):
        nonlocal calls, routing
        calls += 1
        t = time.perf_counter()
        result = original(*args, **kwargs)
        routing += time.perf_counter() - t
        return result

    with patch.object(timetable, "current", lambda: table), patch.object(router, "raptor", counted):
        for repeat in range(3):
            for position, (index, case) in enumerate(sample):
                calls = routing = 0
                with patch.object(planner, "_blocked_stations", return_value=(set(case.blocked), True)), \
                        CaptureQueriesContext(connection) as queries:
                    start = time.perf_counter()
                    cpu = time.process_time()
                    answer = planner.plan_timed(live=False, **case.ask)
                    elapsed = time.perf_counter() - start
                    cpu = time.process_time() - cpu
                # The planned-work oracle can issue another plan after the timed call.
                search_calls, search_seconds = calls, routing
                refused, errors = assess(checks, case, table, answer)
                options = (answer or {}).get("options", [])
                errors = errors + arrival_errors(index, case, options)
                signature = json.dumps(options, sort_keys=True, default=str).encode()
                print(json.dumps(dict(index=index, kind=case.kind, repeat=repeat, position=position,
                                      ms=round(elapsed * 1000, 3), cpu_ms=round(cpu * 1000, 3),
                                      raptor_ms=round(search_seconds * 1000, 3), calls=search_calls, queries=len(queries),
                                      peak_kib=peak(), refused=refused, errors=errors,
                                      options=len(options), digest=hashlib.sha256(signature).hexdigest())), flush=True)


def peak():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def offline(*args, **kwargs):
    raise AssertionError("Network disabled in replay")


if __name__ == "__main__":
    if any(os.environ.get(k) for k in ("DATABASE_URL", "OLD_DATABASE_URL")):
        raise RuntimeError("Use an isolated local environment")
    os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0")
    with patch.object(socket.socket, "connect", offline), patch.object(socket, "getaddrinfo", offline):
        replay()
