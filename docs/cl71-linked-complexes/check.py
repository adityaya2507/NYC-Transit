"""CL-71 baseline (read-only): from a station in a complex whose members have different names, does the timed
planner start through the in-station passage? Compare plan_timed(start=s) with the best of plan_timed(start=t) +
the passage time, over every other member t. Seeded goals. 2017 test timetable, Wed 12 Jul 2017 10:00.
Run from the repo root: python docs/cl71-linked-complexes/check.py"""
import os, sys, random, json, django
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nyctransit.settings"); django.setup()
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from myapp import planner, timetable, transit as tr
table = timetable.Timetable(timetable._read(Path("myapp/testdata/timetable_2017.json.gz")))
WHEN = datetime(2017, 7, 12, 10, 0, tzinfo=timetable.NEW_YORK)
st = tr._stations(); cx = tr.load_exits()["complexes"]
groups = defaultdict(list)
for sid, c in cx.items():
    if sid in st: groups[c].append(sid)
multi = [m for m in groups.values() if len({st[s]["name"] for s in m}) > 1]
rng = random.Random(71)
subway = [s for s in st if s not in tr.rail_stations() and "lat" in st[s]]
pairs = []
for m in multi:
    for s in m:
        for _ in range(3):
            pairs.append((s, rng.choice(subway), m))
rng.shuffle(pairs); pairs = [("454", "276", ["454", "267"])] + pairs[:120]
def best(r):
    """Earliest arrival (epoch seconds) among the options."""
    return min((o["arrive_at"] for o in (r or {}).get("options", []) if o.get("arrive_at")), default=None)
MIN_PASSAGE = 3.0  # minutes, where the MTA lists no time
def passage(a, b):
    """The MTA's change time between two complex members (transfers.txt), at least MIN_PASSAGE."""
    return tr.passage_minutes(a, b, MIN_PASSAGE)
rows = []; worse = []; zero_stop = 0; same_place = 0
with patch("myapp.timetable.current", return_value=table), patch.object(timetable, "downloads_allowed", return_value=False):
    for s, g, m in pairs:
        if g in m: continue
        r = planner.plan_timed(depart=WHEN, live=False, table=table, start=s, goal=g)
        if r and r.get("same_place"): same_place += 1; continue
        own = best(r)
        for o in (r or {}).get("options", []):
            zero_stop += sum(1 for l in o["legs"] if l["kind"] == "ride" and (l.get("from") or {}).get("id") == (l.get("to") or {}).get("id"))
        alt = []
        for t in m:
            if t == s: continue
            walk = passage(s, t)
            from datetime import timedelta
            rt = planner.plan_timed(depart=WHEN + timedelta(minutes=walk), live=False, table=table, start=t, goal=g)
            b = best(rt)
            if b is not None: alt.append(b)
        via = min(alt, default=None)
        rows.append({"start": st[s]["name"], "start_id": s, "goal": st[g]["name"], "goal_id": g,
                     "own_arrive": own, "via_passage_arrive": via,
                     "minutes_saved": None if own is None or via is None else round((own - via) / 60, 1)})
        if own is not None and via is not None and via + 120 < own:
            worse.append(rows[-1])
json.dump(rows, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rows.json"), "w"), indent=1)
print(json.dumps({"pairs": len(rows), "same_place": same_place, "worse_by_over_2_min": len(worse), "zero_stop_rides": zero_stop,
                  "examples": sorted(worse, key=lambda x: -x["minutes_saved"])[:12]}, indent=1))
