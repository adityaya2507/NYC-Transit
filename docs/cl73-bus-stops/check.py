"""CL-73 baseline (read-only): does the nearest-12 bus-stop cap at each end miss better trips? 110 seeded journeys
(random.Random(73)) between a place ~50-90 m from a real bus stop that is over 10 min on foot from the subway and a
random subway station, alternating directions, at 8:00, 12:00, 17:00 and 21:00 on Wed 12 Jul 2017. Variants (end
radius, stops kept, bus patterns per end): today (650 m, 12, 140); 650 m with 24 or 36; 900 m with 24; 650 m with 12
and 280 patterns; 900 m with 36 and 280 patterns. Earliest arrival and seconds per plan. 2017 test timetable,
bundled bus schedule, live=False. Run from the repo root: python docs/cl73-bus-stops/check.py"""
import os, sys, json, time, django
sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nyctransit.settings"); django.setup()
from unittest import mock
from myapp import buses as bus, journey_checks as jc, planner, timetable, transit as tr
table = jc.load_timetable()
bus.current(wait_seconds=120)
import random
from datetime import datetime
rng = random.Random(73)
schedule = bus.current(wait_seconds=120)
stops = [(v[1], v[2]) for v in schedule.stops.values() if 40.49 < v[1] < 40.92 and -74.26 < v[2] < -73.70]
rng.shuffle(stops)
WHENS = [datetime(2017, 7, 12, h, 0, tzinfo=timetable.NEW_YORK) for h in (8, 12, 17, 21)]
subway_ids = [s for s in tr._stations() if s not in tr.rail_stations() and "lat" in tr._stations()[s]]
def far(p):
    pts = tr._start_points(None, p)
    return not pts or min(m for _, m in pts) > 10
VARIANTS = {"today_650m_12": (650, 12, 140), "650m_24": (650, 24, 140), "650m_36": (650, 36, 140), "900m_24": (900, 24, 140),
            "650m_12_patterns_280": (650, 12, 280), "900m_36_patterns_280": (900, 36, 280)}
class Case:
    def __init__(self, kind, ask): self.kind, self.ask = kind, ask
chosen = []
with mock.patch("myapp.timetable.current", return_value=table), mock.patch.object(timetable, "downloads_allowed", return_value=False):
    for lat, lon in stops:
        p = (lat + rng.uniform(-0.0008, 0.0008), lon + rng.uniform(-0.0008, 0.0008))  # an address ~50-90 m from a bus stop
        if not far(p):
            continue
        n = len(chosen)
        ask = {"location": p, "goal": rng.choice(subway_ids)} if n % 2 == 0 else {"start": rng.choice(subway_ids), "goal_point": p}
        ask["depart"] = WHENS[n % len(WHENS)]
        chosen.append(Case("from_bus_place" if n % 2 == 0 else "to_bus_place", ask))
        if len(chosen) >= 110:
            break
    rows = []
    for c in chosen:
        end = c.ask.get("location") or c.ask.get("goal_point")
        row = {"kind": c.kind, "point": end, "stops_650m": len(schedule.near(end, 650)), "stops_900m": len(schedule.near(end, 900))}
        for name, (metres, stops, patterns) in VARIANTS.items():
            with mock.patch.object(bus, "NEAR_END_METRES", metres), mock.patch.object(bus, "NEAR_END_STOPS", stops),                     mock.patch.object(planner, "MAX_BUS_PATTERNS_PER_END", patterns):
                t = time.time()
                r = planner.plan_timed(live=False, table=table, **c.ask)
                row[name + "_s"] = round(time.time() - t, 2)
            arr = [o["arrive_at"] for o in (r or {}).get("options", []) if o.get("arrive_at")]
            row[name] = min(arr) if arr else None
            if name == "today_650m_12":
                row["walk_m"] = min((o.get("walk_m") or 0 for o in (r or {}).get("options", [])), default=None)
        rows.append(row)
base = "today_650m_12"
summary = {"journeys": len(rows), "ends_with_over_12_stops_650m": sum(1 for r in rows if r["stops_650m"] > 12),
           "median_stops_650m": sorted(r["stops_650m"] for r in rows)[len(rows) // 2]}
for name in VARIANTS:
    if name == base: continue
    better = [(r[base] - r[name]) / 60 for r in rows if r[base] and r[name] and r[name] < r[base] - 60]
    worse = [(r[name] - r[base]) / 60 for r in rows if r[base] and r[name] and r[name] > r[base] + 60]
    gained = sum(1 for r in rows if r[name] and not r[base])
    summary[name] = {"earlier_by_over_1_min": len(better), "max_min_saved": round(max(better, default=0), 1),
                     "median_min_saved": round(sorted(better)[len(better) // 2], 1) if better else 0,
                     "later": len(worse), "found_where_today_none": gained,
                     "median_s": sorted(r[name + "_s"] for r in rows)[len(rows) // 2],
                     "p90_s": sorted(r[name + "_s"] for r in rows)[int(len(rows) * 0.9)]}
summary[base] = {"median_s": sorted(r[base + "_s"] for r in rows)[len(rows) // 2],
                 "p90_s": sorted(r[base + "_s"] for r in rows)[int(len(rows) * 0.9)], "no_option": sum(1 for r in rows if not r[base])}
json.dump(rows, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "rows.json"), "w"), indent=1)
print(json.dumps(summary, indent=1))
