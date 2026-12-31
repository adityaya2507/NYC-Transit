"""Dump every matrix answer (timed planner) as JSON lines: python replay.py <repo> <out>"""
import os, sys, json
repo, out = sys.argv[1], sys.argv[2]
out = os.path.abspath(out)
sys.path.insert(0, repo); os.chdir(repo)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nyctransit.settings")
os.environ["TIMETABLE_DOWNLOAD"] = "0"
import django; django.setup()
from unittest import mock
from myapp import journey_checks, planner
table = journey_checks.load_timetable()
cs = journey_checks.cases(table)
with open(out, "w") as f, mock.patch("myapp.timetable.current", return_value=table):
    for n, case in enumerate(cs):
        with mock.patch("myapp.planner._blocked_stations", return_value=(set(case.blocked), True)):
            a = planner.plan_timed(live=False, **case.ask)
        opts = None if a is None else [
            {"leave": o["leave_at"], "arrive": o["arrive_at"], "fare": (o.get("fare") or {}).get("total"), "labels": o.get("labels"),
             "legs": [(l.get("kind"), l.get("route"), (l.get("from") or {}).get("id"), (l.get("to") or {}).get("id"), l.get("depart")) for l in o.get("legs", [])]}
            for o in a["options"]]
        f.write(json.dumps({"n": n, "case": str(case), "opts": opts}, default=str) + "\n")
