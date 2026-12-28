"""Offline paired experiment only. Retain one successful binary search result per request."""
import json
import random
import time
from unittest.mock import patch

from myapp import buses, journey_checks as checks, planner, router, timetable

original = router.raptor
latest = planner._latest_departure


def measure(case, reuse):
    saved = None
    calls = 0

    def find(run, target, earliest, options):
        def remember(at, opts):
            nonlocal saved
            found = run(at, opts)
            if reuse and any(j["arrive"] <= target for j in found):
                saved = (at, opts, found)
            return found
        return latest(remember, target, earliest, options)

    def count(routes, serving, walks, starts, goals, depart, options):
        nonlocal calls, saved
        if saved is not None and depart == saved[0] and options is saved[1]:
            result = saved[2]
            saved = None
            return result
        calls += 1
        return original(routes, serving, walks, starts, goals, depart, options)

    with patch.object(planner, "_latest_departure", find), patch.object(router, "raptor", count), \
            patch.object(planner, "_blocked_stations", return_value=(set(case.blocked), True)):
        t = time.perf_counter()
        result = planner.plan_timed(live=False, **case.ask)
        elapsed = time.perf_counter() - t
    return json.dumps(result, sort_keys=True, default=str), calls, elapsed


with patch("socket.socket.connect", side_effect=AssertionError("offline")), \
        patch("socket.getaddrinfo", side_effect=AssertionError("offline")):
    table = checks.load_timetable()
    assert buses.current(wait_seconds=60)
    cases = random.Random(49).sample(checks.cases(table), 500)
    selected = [c for c in cases if "arrive_by" in c.ask][:12]
    with patch.object(timetable, "current", return_value=table):
        for i, case in enumerate(selected):
            pair = {flag: measure(case, flag) for flag in (bool(i % 2), not i % 2)}
            before, after = pair[False], pair[True]
            print(i, case.kind, before[1], after[1], before[2], after[2], before[0] == after[0], flush=True)
            assert before[0] == after[0]
