"""CL-73 before/after (read-only): the same 110 seeded journeys as #282's check.py (random.Random(73): a place ~50-90 m
from a real bus stop over 10 min on foot from the subway, and a random subway station, alternating directions, at
8:00, 12:00, 17:00 and 21:00 on Wed 12 Jul 2017). Three ways of choosing the bus stops at the place's end:
  before:      the nearest 12 within 650 m (the code before CL-73)
  nearest_36:  the nearest 36 within 900 m (#282's best variant)
  route_aware: planner._end_stops, every route and direction's nearest within 900 m, then the nearest, 36 in all
Earliest arrival and seconds per plan. 2017 test timetable, bundled bus schedule, live=False.
Run from the repo root: python docs/cl73-bus-stops/compare.py"""
import os, sys, json, time, random, django
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nyctransit.settings"); django.setup()
from datetime import datetime
from unittest import mock
from myapp import buses as bus, journey_checks as jc, planner, timetable, transit as tr

table = jc.load_timetable()
schedule = bus.current(wait_seconds=120)
rng = random.Random(73)
stops = [(v[1], v[2]) for v in schedule.stops.values() if 40.49 < v[1] < 40.92 and -74.26 < v[2] < -73.70]
rng.shuffle(stops)
WHENS = [datetime(2017, 7, 12, h, 0, tzinfo=timetable.NEW_YORK) for h in (8, 12, 17, 21)]
subway_ids = [s for s in tr._stations() if s not in tr.rail_stations() and "lat" in tr._stations()[s]]
route_aware = planner._end_stops
VARIANTS = {
    "before": (650, 12, lambda sch, found: found[:12]),
    "nearest_36": (900, 36, lambda sch, found: found[:36]),
    "route_aware": (900, 36, route_aware),
}


def far(p):
    pts = tr._start_points(None, p)
    return not pts or min(m for _, m in pts) > 10


asks = []
with mock.patch("myapp.timetable.current", return_value=table), mock.patch.object(timetable, "downloads_allowed", return_value=False):
    for lat, lon in stops:
        p = (lat + rng.uniform(-0.0008, 0.0008), lon + rng.uniform(-0.0008, 0.0008))
        if not far(p):
            continue
        n = len(asks)
        ask = {"location": p, "goal": rng.choice(subway_ids)} if n % 2 == 0 else {"start": rng.choice(subway_ids), "goal_point": p}
        ask["depart"] = WHENS[n % len(WHENS)]
        asks.append(ask)
        if len(asks) >= 110:
            break
    rows = []
    for ask in asks:
        end = ask.get("location") or ask.get("goal_point")
        row = {"point": end}
        for name, (metres, count, choose) in VARIANTS.items():
            with mock.patch.object(planner, "END_STOPS_METRES", metres), mock.patch.object(planner, "END_STOPS", count), \
                    mock.patch.object(planner, "_end_stops", choose):
                t = time.time()
                r = planner.plan_timed(live=False, table=table, **ask)
                row[name + "_s"] = round(time.time() - t, 2)
            arr = [o["arrive_at"] for o in (r or {}).get("options", []) if o.get("arrive_at")]
            row[name] = min(arr) if arr else None
        rows.append(row)
summary = {"journeys": len(rows)}
for name in VARIANTS:
    s = sorted(r[name + "_s"] for r in rows)
    summary[name] = {"median_s": s[len(s) // 2], "p90_s": s[int(len(s) * 0.9)], "no_option": sum(1 for r in rows if not r[name])}
    if name == "before":
        continue
    better = sorted((r["before"] - r[name]) / 60 for r in rows if r["before"] and r[name] and r[name] < r["before"] - 60)
    worse = sorted((r[name] - r["before"]) / 60 for r in rows if r["before"] and r[name] and r[name] > r["before"] + 60)
    summary[name].update({"earlier_by_over_1_min": len(better), "median_min_saved": better[len(better) // 2] if better else 0,
                          "max_min_saved": round(max(better, default=0), 1), "later_by_over_1_min": len(worse),
                          "max_min_lost": round(max(worse, default=0), 1),
                          "lost_its_only_option": sum(1 for r in rows if r["before"] and not r[name])})
print(json.dumps(summary, indent=1))
json.dump(rows, sys.stderr, indent=1)
