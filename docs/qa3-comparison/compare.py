"""QA3-02 stage 1: the timed planner against an independent route-finder on the same timetable.

    python docs/qa3-comparison/compare.py [out.csv]      (from the repository root; offline)

The reference is a connection scan (every train hop of the day in time order), written for this check. It shares the
planner's inputs (trains, walking links, change times) but none of its search code (router.raptor, planner._choose).
It returns the earliest arrival that is physically possible, so for each journey:
  * planner earlier than the reference = an impossible trip (a defect);
  * planner later = it missed or left out a quicker way (look at why).
It says nothing about whether the timetable itself, the walks or the fares match the real world.
"""
import csv
import os
import random
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "nyctransit.settings")
import django  # noqa: E402

django.setup()
from myapp import ferry, planner, timetable  # noqa: E402
from myapp import transit as tr  # noqa: E402

NY = timetable.NEW_YORK
SEED = 20261228
ROUNDS = 4  # 500 journeys
TIMES = [("Wed 08:15", datetime(2017, 7, 12, 8, 15, tzinfo=NY)), ("Wed 13:00", datetime(2017, 7, 12, 13, 0, tzinfo=NY)),
         ("Wed 23:40", datetime(2017, 7, 12, 23, 40, tzinfo=NY)), ("Sat 17:45", datetime(2017, 7, 15, 17, 45, tzinfo=NY)),
         ("Sun 02:30", datetime(2017, 7, 16, 2, 30, tzinfo=NY))]
BOROUGHS = ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"]
INF = 10 ** 12
WALK = "walk"


class Reference:
    def __init__(self, table):
        self.table, self.days = table, {}
        self.walks = tr._graph()[2]

    def connections(self, day):
        if day not in self.days:
            out = []
            for i, (p, starts) in enumerate(zip(self.table.patterns, self.table.starts_for(day))):
                stops, off = p["stops"], p["offsets"]
                for s in starts:
                    for u in range(len(stops) - 1):
                        out.append((s + off[u], s + off[u + 1], stops[u], stops[u + 1], (i, s), p["dir"], p["route"]))
            for k, r in enumerate(ferry.routes(day)):  # the Staten Island Ferry's published pattern
                out += [(s, s + ferry.CROSSING_SECONDS, r.stops[0], r.stops[1], ("ferry", k, s), r.direction, r.route) for s in r.starts]
            out.sort(key=lambda c: (c[0], c[1]))
            self.days[day] = out
        return self.days[day]

    def earliest(self, start, goal, moment, inside_only=False):
        """(arrival in seconds of the service day, [(route, from, to)]) or None."""
        day, now = timetable.service_day(moment)
        goals = set(tr._siblings(goal))
        ready = defaultdict(dict)  # station -> {how you got there: (time, back pointer)}
        on = {}  # trip -> (station boarded, back pointer)
        best = (INF, None)

        def reach(sid, how, at, back):
            nonlocal best
            if at < ready[sid].get(how, (INF,))[0]:
                ready[sid][how] = (at, back)
                if sid in goals and at < best[0]:
                    best = (at, back)
                return True
            return False

        def walk_from(sid, at, back):
            for other, minutes, inside in self.walks.get(sid, ()):
                if inside or not inside_only:
                    reach(other, WALK, at + minutes * 60, back)

        for sid in tr._siblings(start):
            reach(sid, WALK, now, ())
        for sid in tr._siblings(start):
            walk_from(sid, now, ())
        for dep, arr, a, b, trip, direction, route in self.connections(day):
            if dep < now:
                continue
            if dep >= best[0]:
                break
            if trip not in on:
                for how, (at, back) in ready[a].items():
                    if at + (0 if how == WALK else tr.change_seconds(a, how == direction)) <= dep:
                        on[trip] = (a, back)
                        break
                else:
                    continue
            boarded, back = on[trip]
            here = back + ((route, boarded, b),)
            if reach(b, direction, arr, here):
                walk_from(b, arr, here)
        return None if best[1] is None else best


def sample(rounds=ROUNDS):
    """`rounds` x 125 journeys: one per borough pair and time each round. Round 1 is always the same 125."""
    r = random.Random(SEED)
    by = defaultdict(list)
    for s in sorted(tr.catalog()["stations"], key=lambda s: str(s["id"])):
        by[s["borough"]].append(s["id"])
    cases = []
    for _ in range(rounds):
        for a in BOROUGHS:
            for b in BOROUGHS:
                for label, moment in TIMES:
                    x, y = r.choice(by[a]), r.choice(by[b])
                    while y in tr._siblings(x):
                        y = r.choice(by[b])
                    cases.append((a, b, label, moment, x, y))
    return cases


def main(out):
    table = timetable.Timetable(timetable._read(Path("myapp/testdata/timetable_2017.json.gz")))
    ref = Reference(table)
    rows, took = [], []
    for a, b, label, moment, x, y in sample():
        began = time.perf_counter()
        with patch("myapp.timetable.current", return_value=table), patch.object(timetable, "downloads_allowed", return_value=False):
            answer = planner.plan_timed(start=x, goal=y, depart=moment, live=False, table=table, avoid=("bus",)) or {"options": []}
        took.append((time.perf_counter() - began, a, b, label, tr.station_name(x), tr.station_name(y)))
        midnight = timetable.midnight_epoch(timetable.service_day(moment)[0])
        options = answer["options"]
        best = min(options, key=lambda o: o["arrive_at"]) if options else None
        # The reference has no railroads (LIRR, Metro-North), so only trips without them are compared
        by_rail = lambda o: any(l["kind"] == "ride" and tr.is_rail(l["route"]) for l in o["legs"])
        rail_quicker = bool(best and by_rail(best))
        options = [o for o in options if not by_rail(o)]
        best = min(options, key=lambda o: o["arrive_at"]) if options else None
        found, free = ref.earliest(x, y, moment), ref.earliest(x, y, moment, inside_only=True)
        words = lambda legs: " > ".join(legs) or "-"
        nycferry = any(l.get("mode") == "nycferry" for o in options for l in o["legs"])
        rows.append({
            "from_borough": a, "to_borough": b, "when": label, "from": f"{tr.station_name(x)} [{x}]", "to": f"{tr.station_name(y)} [{y}]",
            "planner_min": round((best["arrive_at"] - moment.timestamp()) / 60, 1) if best else "",
            "first_shown_min": round((options[0]["arrive_at"] - moment.timestamp()) / 60, 1) if best else "",
            "reference_min": round((midnight + found[0] - moment.timestamp()) / 60, 1) if found else "",
            "reference_one_fare_min": round((midnight + free[0] - moment.timestamp()) / 60, 1) if free else "",
            "planner_route": words([l["route"] for l in best["legs"] if l["kind"] == "ride"]) if best else "-",
            "planner_fare": best["fare"]["total"] if best else "", "options": len(options), "nyc_ferry": nycferry, "railroad_was_quicker": rail_quicker,
            "reference_route": words([f"{r} {tr.station_name(f)}-{tr.station_name(t)}" for r, f, t in found[1]]) if found else "-",
        })
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    took.sort(reverse=True)
    print(f"planner seconds: median {took[len(took) // 2][0]:.2f}, 95th percentile {took[len(took) // 20][0]:.2f}, slowest {[(round(t[0], 2), *t[1:]) for t in took[:5]]}")
    return rows


if __name__ == "__main__":
    rows = main(sys.argv[1] if len(sys.argv) > 1 else "comparison.csv")
    both = [r for r in rows if r["planner_min"] != "" and r["reference_min"] != ""]
    gap = lambda r: r["planner_min"] - r["reference_min"]
    print(f"{len(rows)} journeys, {len(both)} answered by both")
    print("planner earlier (impossible unless by NYC Ferry, which the reference leaves out):", [(r["from"], r["to"], r["when"], gap(r), r["nyc_ferry"]) for r in both if gap(r) < -0.6])
    print("same (within 1 min):", sum(abs(gap(r)) <= 1 for r in both), "| 1-5 later:", sum(1 < gap(r) <= 5 for r in both), "| more than 5 later:", sum(gap(r) > 5 for r in both))
    print("only one answered:", [(r["from"], r["to"], r["when"], r["planner_min"], r["reference_min"]) for r in rows if (r["planner_min"] == "") != (r["reference_min"] == "")])
    print("neither:", sum(r["planner_min"] == "" and r["reference_min"] == "" for r in rows))
