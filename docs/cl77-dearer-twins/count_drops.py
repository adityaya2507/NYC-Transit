"""CL-77: which options the dearer-twin rule drops across the journey matrix (timed planner, offline, 2017 timetable).

Run from the repo root: PYTHONHASHSEED=0 python docs/cl77-dearer-twins/count_drops.py > drops.jsonl
Prints one JSON line per journey whose answer lost an option, then a summary line.
"""
import json, os, socket, sys
from collections import Counter
from unittest.mock import patch

def offline(*a, **k): raise AssertionError("net")

os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0")
sys.path.insert(0, os.getcwd())
fare = lambda o: (o.get("fare") or {}).get("total")
brief = lambda o: dict(routes=o.get("routes"), fare=fare(o), minutes=o.get("minutes"), walk_m=o.get("walk_m"),
                       leave_at=o.get("leave_at"), arrive_at=o.get("arrive_at"), transfers=o.get("transfers"))

with patch.object(socket.socket, "connect", offline), patch.object(socket, "getaddrinfo", offline):
    import django; django.setup()
    from myapp import buses, planner, timetable, journey_checks as checks
    table = checks.load_timetable(); buses.current(wait_seconds=60)
    real = planner._drop_dearer_twins
    seen = []

    def spy(options):
        kept = real(options)
        seen.append(([brief(o) for o in options if not any(o is k for k in kept)], [brief(o) for o in kept]))
        return kept

    totals = Counter()
    with patch.object(timetable, "current", lambda: table), patch.object(planner, "_drop_dearer_twins", spy):
        for idx, case in enumerate(checks.cases(table)):
            seen.clear()
            with patch.object(planner, "_blocked_stations", return_value=(set(case.blocked), True)):
                planner.plan_timed(live=False, **case.ask)
            totals["journeys"] += 1
            dropped = [d for d, _ in seen if d]
            if dropped:
                totals["journeys_with_a_drop"] += 1
                totals["options_dropped"] += sum(len(d) for d in dropped)
                print(json.dumps(dict(index=idx, kind=case.kind, dropped=dropped[-1], kept=seen[-1][1])), flush=True)
    print(json.dumps(dict(summary=dict(totals))))
