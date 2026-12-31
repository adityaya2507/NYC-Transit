"""CL-82: which journey-matrix cases get a different first option from the BUG-105 lead rule.

Runs every case once (offline, 2017 test timetable, PYTHONHASHSEED=0) and, at the lead step, works out both the old
rule (only a street re-entry counts as paying twice) and the new one (any higher regular fare). Prints one JSON line
per case whose lead changes, then a summary. Usage: PYTHONHASHSEED=0 python docs/cl82-dearer-lead/compare_leads.py
"""
import json
import os
import sys
from unittest.mock import patch

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nyctransit.settings")
import django  # noqa: E402

django.setup()
from myapp import buses, journey_checks, planner, timetable  # noqa: E402

new_rule = planner._cheaper_lead


def old_rule(lead, options, when, pays_twice, omny_only):
    if pays_twice(lead):
        one_fare = [o for o in options if not pays_twice(o) and omny_only(o)]
        if one_fare:
            best = min(one_fare, key=lambda o: (when(o), o["transfers"]))
            if when(best) - when(lead) < planner.SECOND_FARE_MIN_SAVING_SECONDS:
                return best
    return lead


seen = []


def both(lead, options, when, pays_twice, omny_only):
    old, new = old_rule(lead, options, when, pays_twice, omny_only), new_rule(lead, options, when, pays_twice, omny_only)
    if old is not new:
        seen.append((old, new, when))
    return new


def describe(o):
    return {"fare": o["fare"]["total"], "routes": o["routes"], "arrive": o["arrive_at"], "leave": o["leave_at"],
            "walk_m": o["walk_m"], "transfers": o["transfers"]}


table = journey_checks.load_timetable()
buses.current(wait_seconds=60)
cases = journey_checks.cases(table)
changed = 0
with patch.object(planner, "_cheaper_lead", both), patch("myapp.timetable.current", return_value=table), \
        patch.object(timetable, "downloads_allowed", return_value=False):
    for index, case in enumerate(cases):
        seen.clear()
        with patch.object(planner, "_blocked_stations", return_value=(set(case.blocked), True)):
            planner.plan_timed(live=False, **case.ask)
        if seen:
            changed += 1
            old, new, when = seen[-1]
            print(json.dumps({"case": index, "kind": case.kind, "old_lead": describe(old), "new_lead": describe(new),
                              "slower_s": when(new) - when(old)}))
print(json.dumps({"cases": len(cases), "lead_changed": changed}))
