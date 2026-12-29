"""Codex's BUG-100 criteria (#283, 8186490213): split each dearer twin into a strict loss or a real trade-off.

Re-runs only the journey-matrix cases listed in matrix-twins-<sha>.jsonl (timed planner, offline). For every
cheaper option with a dearer twin (same leave, arrive and rides), the twin is:
  dominated  - it walks no less than the cheaper option (walk_m), so dropping it loses nothing;
  covered    - it walks less, but ONE other option in the answer is at least as good on every count at once: no dearer,
               leaves no earlier, arrives no later, changes no more and walks no more, and strictly better on at
               least one of them (Codex, 8191655872; the same single-replacement rule as #286's loses()). Every
               option in a step-free answer is already step-free, so access constraints hold for the replacement;
  tradeoff   - it is the only option offering that shorter walk at that time and fare (keep it).
"""
import json, os, socket, sys
from collections import Counter
from unittest.mock import patch

def offline(*a, **k): raise AssertionError("net")

os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0")
sys.path.insert(0, os.getcwd())
SOURCE = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "matrix-twins-863ceb6.jsonl")
wanted = {json.loads(line)["index"] for line in open(SOURCE)}
fare = lambda o: (o.get("fare") or {}).get("total")
def covers(c, b):
    """c can stand in for b: no worse on fare, departure, arrival, changes and walking, strictly better on one."""
    if fare(c) is None:
        return False
    no_worse = (fare(c) <= fare(b) and c["leave_at"] >= b["leave_at"] and c["arrive_at"] <= b["arrive_at"]
                and c["transfers"] <= b["transfers"] and c["walk_m"] <= b["walk_m"])
    better = (fare(c) < fare(b) or c["leave_at"] > b["leave_at"] or c["arrive_at"] < b["arrive_at"]
              or c["transfers"] < b["transfers"] or c["walk_m"] < b["walk_m"])
    return no_worse and better


rides = lambda o: [l.get("route") for l in o["legs"] if l["kind"] == "ride"]

with patch.object(socket.socket, "connect", offline), patch.object(socket, "getaddrinfo", offline):
    import django; django.setup()
    from myapp import buses, planner, timetable, journey_checks as checks
    table = checks.load_timetable(); buses.current(wait_seconds=60)
    cases = checks.cases(table)
    verdicts = Counter(); found = 0
    with patch.object(timetable, "current", lambda: table):
        for idx, case in enumerate(cases):
            if idx not in wanted:
                continue
            with patch.object(planner, "_blocked_stations", return_value=(set(case.blocked), True)):
                ans = planner.plan_timed(live=False, **case.ask)
            opts = (ans or {}).get("options", [])
            for a in opts:
                for b in opts:
                    if b is a or fare(a) is None or fare(b) is None or not fare(a) < fare(b):
                        continue
                    if (a.get("leave_at"), a.get("arrive_at"), a.get("transfers")) != (b.get("leave_at"), b.get("arrive_at"), b.get("transfers")):
                        continue
                    found += 1
                    if b["walk_m"] >= a["walk_m"]:
                        verdict = "dominated"
                    elif any(c is not a and c is not b and covers(c, b) for c in opts):
                        verdict = "covered"
                    else:
                        verdict = "tradeoff"
                    verdicts[verdict] += 1
                    others = [(fare(c), c.get("minutes"), c["walk_m"], c.get("transfers"), c.get("leave_at")) for c in opts if c is not a and c is not b]
                    print(json.dumps(dict(index=idx, kind=case.kind, verdict=verdict, fare=[fare(a), fare(b)],
                                          walk_m=[a["walk_m"], b["walk_m"]], minutes=a.get("minutes"),
                                          cheap_routes=rides(a), dear_routes=rides(b), others=others)), flush=True)
    print("cases re-run", len(wanted), "twin pairs", found, dict(verdicts))
