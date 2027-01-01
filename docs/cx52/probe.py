"""Break down five slow baseline cases by search phase, outside latency samples."""
import os
import socket
import sys
import time
from collections import Counter
from unittest.mock import patch

from replay import offline


def search_phase(frame):
    """Attribute a router call to the caller of plan_timed's run, across helper layers."""
    while frame and frame.f_code.co_qualname != "plan_timed.<locals>.run":
        if frame.f_code.co_name == "plan_timed":
            break
        frame = frame.f_back
    if not frame or frame.f_code.co_qualname != "plan_timed.<locals>.run" or not frame.f_back:
        raise RuntimeError("RAPTOR call outside plan_timed.run: check the probe against the planner")
    caller = frame.f_back
    if caller.f_code.co_name == "<lambda>" and caller.f_back:
        caller = caller.f_back
    return caller.f_code.co_name


def profile():
    import django
    django.setup()
    from myapp import buses, journey_checks as checks, planner, router, timetable

    table = checks.load_timetable()
    if buses.current(wait_seconds=60) is None:
        raise RuntimeError("Missing bus schedule")
    cases = checks.cases(table)
    original = router.raptor

    def track(routes, serving, walks, starts, goals, depart, options):
        phase = search_phase(sys._getframe(1))
        calls[phase] += 1
        # Hold strong references so object IDs cannot be recycled during this request.
        for obj in (routes, serving, walks, starts, goals, options):
            refs[id(obj)] = obj
        keys[tuple(map(id, (routes, serving, walks, starts, goals, options))) + (depart,)] += 1
        start = time.perf_counter()
        result = original(routes, serving, walks, starts, goals, depart, options)
        totals[phase] += time.perf_counter() - start
        return result

    with patch.object(timetable, "current", lambda: table), patch.object(router, "raptor", track):
        for index in (292, 276, 727, 215, 284):
            case = cases[index]
            keys, calls, totals, refs = Counter(), Counter(), Counter(), {}
            with patch.object(planner, "_blocked_stations", return_value=(set(case.blocked), True)):
                answer = planner.plan_timed(live=False, **case.ask)
            print(index, case.kind, len((answer or {}).get("options", [])), dict(calls),
                  {k: round(v, 3) for k, v in totals.items()}, "repeated identities", sum(keys.values()) - len(keys))


if __name__ == "__main__":
    if os.environ.get("DATABASE_URL") or os.environ.get("OLD_DATABASE_URL"):
        raise RuntimeError("Use the clean environment in the README")
    os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0")
    with patch.object(socket.socket, "connect", offline), patch.object(socket, "getaddrinfo", offline):
        profile()
