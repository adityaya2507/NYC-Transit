"""Offline replay of Gemini's C09/C12/C14 on the checked-out tree (2017 test timetable, bundled buses, no network)."""
import os, sys, json, socket
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nyctransit.settings")
sys.path.insert(0, os.getcwd())
socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(OSError("network blocked"))
import django; django.setup()
from datetime import datetime
from myapp import planner, timetable, journey_checks, transit as tr, buses
buses.load()
table = journey_checks.load_timetable()
when = datetime(2017, 7, 12, 10, 0, tzinfo=timetable.NEW_YORK)
CASES = {
    "C12 Jersey City -> WTC": dict(location=(40.7178, -74.0431), goal_point=(40.7127, -74.0119)),
    "C14 Governors Island -> 317": dict(location=(40.6895, -74.0168), goal="317"),
    "C09 JFK T4 -> 318": dict(location=(40.6413, -73.7781), goal="318"),
}
def walks(o):
    out = []
    for l in o.get("legs", []):
        if l.get("kind") == "walk":
            f = (l.get("from") or {}).get("name"); t = (l.get("to") or {}).get("name")
            out.append(f"walk {l.get('minutes')} min {l.get('metres', l.get('distance_m'))} m {f}->{t} how={l.get('how')}")
        elif l.get("kind") == "ride":
            out.append(f"{l.get('mode','subway')} {l.get('route')} {(l.get('from') or {}).get('name')}->{(l.get('to') or {}).get('name')}")
    return out
for name, ask in CASES.items():
    for label, fn in (("timed", lambda: planner.plan_timed(depart=when, table=table, live=False, **ask)),
                      ("typical", lambda: tr.plan_trip(**{k: v for k, v in ask.items()}))):
        try:
            r = fn()
        except Exception as e:
            print(name, label, "ERROR", repr(e)[:200]); continue
        opts = (r or {}).get("options", []) if isinstance(r, dict) else []
        print(f"\n## {name} [{label}] options={len(opts)} keys={sorted((r or {}).keys())[:12] if isinstance(r, dict) else type(r)}")
        for o in opts[:5]:
            print("  -", o.get("minutes"), "min", o.get("labels"), "fare", o.get("fare"), "|", " ; ".join(walks(o)))
