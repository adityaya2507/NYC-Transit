"""journey_checks matrix (seeded), timed planner offline: count options with a dearer twin (same leave, arrive, rides)."""
import json, os, socket, sys
from collections import Counter
from unittest.mock import patch
def offline(*a, **k): raise AssertionError("net")
os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0")
sys.path.insert(0, os.getcwd())
with patch.object(socket.socket, "connect", offline), patch.object(socket, "getaddrinfo", offline):
    import django; django.setup()
    from myapp import buses, planner, timetable, journey_checks as checks
    table = checks.load_timetable(); buses.current(wait_seconds=60)
    cases = checks.cases(table)
    seen = Counter(); hit = Counter(); n = 0
    with patch.object(timetable, "current", lambda: table):
        for idx, case in enumerate(cases):
            with patch.object(planner, "_blocked_stations", return_value=(set(case.blocked), True)):
                ans = planner.plan_timed(live=False, **case.ask)
            seen[case.kind] += 1
            opts = (ans or {}).get("options", [])
            for a in opts:
                b = [b for b in opts if b is not a and (a.get("fare") or {}).get("total") is not None and (b.get("fare") or {}).get("total") is not None
                     and a["fare"]["total"] < b["fare"]["total"] and a.get("leave_at") == b.get("leave_at") and a.get("arrive_at") == b.get("arrive_at")
                     and a.get("transfers") == b.get("transfers")]
                if b:
                    hit[case.kind] += 1
                    print(json.dumps(dict(index=idx, kind=case.kind, ask={k: str(v) for k, v in case.ask.items()}, cheap=a["fare"]["total"], dear=b[0]["fare"]["total"],
                                          walk=(a.get("walk_m"), b[0].get("walk_m")), minutes=a.get("minutes"),
                                          cheap_routes=[l.get("route") for l in a["legs"] if l["kind"] == "ride"], dear_routes=[l.get("route") for l in b[0]["legs"] if l["kind"] == "ride"])), flush=True)
            n += 1
    print("cases", n, dict(seen)); print("journeys with a dearer twin", sum(hit.values()), dict(hit))
