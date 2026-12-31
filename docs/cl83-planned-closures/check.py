"""CL-83: are the options the timed planner shows during planned work worth showing?

    python docs/cl83-planned-closures/check.py [out.csv]   (from the repository root; offline, a few minutes)

CL-72 (docs/cl72-route-quality) checked ordinary trips and CL-80 arrive-by and step-free ones. This runs CL-72's seeded
journeys again with a planned suspension, the way `planned.suspensions_at` hands one to the planner:

  * the closure: from each journey's quickest ordinary option, one subway ride is picked (seeded), and a run of
    consecutive stations it passes is closed on that line: CLOSURE_MIN..CLOSURE_MAX as a target, capped by the
    stations the ride has between the trip's ends (so 1..CLOSURE_MAX in practice) (never the trip's own ends, as
    planned work names stations, not riders). `plan_timed(suspensions={"segments": {line: stations}})`.
  * two variants: "closed" (no shuttle buses) and "shuttle" (the alert says free shuttle buses run: the same
    stations in `suspensions["shuttles"]`).

Every option is checked against the others shown and against CL-80's independent forward search, given the same
closure: the closed line's trains don't stop at or run through the closed stations (a train is split there, so a
ride can't cross the gap), and in the shuttle variant the shuttle buses `shuttles.shuttle_routes` lays on are
added as connections (shared input, like the trains). Findings:

  through closure  a train ride of the closed line boards, gets off or passes a closed station
                   (fine only when the search, too, finds no other way within its 4 rides: then "only way")
  missing / extra change / dominated   as in CL-72
  no trip          the planner shows nothing while the search finds a way
  shuttle slower   (shuttle variant) the lead uses a shuttle bus but the closed variant's best trip that keeps off
                   the closure arrives at least SLOW_MINUTES sooner (a trip through the closure doesn't count: it
                   isn't running)

2017 test timetable, buses left out (CL-73), offline (live=False, downloads off), elevators all working.
"""
import csv
import importlib.util
import os
import random
import sys
import time
from collections import defaultdict
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.getcwd())
_spec = importlib.util.spec_from_file_location("cl80", Path("docs/cl80-arrive-by-step-free/check.py"))
cl80 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cl80)  # loads CL-72's check and sets Django up
cl72 = cl80.cl72

from myapp import planner, timetable  # noqa: E402
from myapp import shuttles as shuttle_buses  # noqa: E402
from myapp import transit as tr  # noqa: E402

CLOSURE_SEED = 20270102
CLOSURE_MIN, CLOSURE_MAX = 2, 5  # stations closed in a row
SLOW_MINUTES = cl72.SLOW_MINUTES
VARIANTS = ("closed", "shuttle")


class Closed(cl80.Reference):
    """CL-80's forward search on the trains of `plain`, with `route` not running at `stations`. A train of that line
    is split where it would stop at or pass a closed station: the part before and the part after are separate
    trips, so no ride crosses the gap. `extra` connections (shuttle buses) are added."""

    def __init__(self, plain, route, stations, extra=()):
        super().__init__(plain.table, share=plain)
        self.days = {}
        self.plain, self.route, self.stations, self.extra = plain, route, frozenset(stations), list(extra)

    def connections(self, day):
        if day not in self.days:
            out = [c for c in self.plain.connections(day) if c[6] != self.route]
            for i, (p, starts) in enumerate(zip(self.table.patterns, self.table.starts_for(day))):
                if p["route"] != self.route:
                    continue
                stops, off = p["stops"], p["offsets"]
                for s in starts:
                    part = 0
                    for u in range(len(stops) - 1):
                        if stops[u] in self.stations or stops[u + 1] in self.stations:
                            part += 1
                            continue
                        out.append((s + off[u], s + off[u + 1], stops[u], stops[u + 1], (i, s, part), p["dir"],
                                    p["route"]))
            for day_seconds in self.extra_for(day):
                out.append(day_seconds)
            out.sort(key=lambda c: (c[0], c[1]))
            self.days[day] = out
        return self.days[day]

    def extra_for(self, _day):
        return self.extra


def shuttle_connections(table, route, stations):
    out = []
    for k, r in enumerate(shuttle_buses.shuttle_routes(table, {route: frozenset(stations)})):
        for s in r.starts:
            for u in range(len(r.stops) - 1):
                out.append((s + r.offsets[u], s + r.offsets[u + 1], r.stops[u], r.stops[u + 1], ("shuttle", k, s),
                            r.direction, r.route))
    return out


def is_shuttle(leg):
    return leg.get("mode") == shuttle_buses.SHUTTLE_MODE


def train_rides(o):
    return [l for l in cl72.rides(o) if not is_shuttle(l)]


def through(o, route, stations):
    """Closed stations a train ride of `route` boards, leaves or passes."""
    hit = set()
    for l in train_rides(o):
        if l.get("route") != route:
            continue
        ids = [l["from"].get("id"), l["to"].get("id")] + [s.get("id") for s in l.get("stops") or []]
        hit |= {str(s) for s in ids if s in stations}
    return sorted(hit)


def pick_closure(options, ends, r, routes):
    """(route, stations) on one subway ride of the quickest option, or None."""
    if not options:
        return None
    quickest = min(options, key=lambda o: o["arrive_at"])
    choices = []
    for l in train_rides(quickest):
        route = l.get("route")
        if route not in routes:
            continue  # railroad, ferry: no planned subway suspension
        ids = [s.get("id") for s in l.get("stops") or []] or [l["from"].get("id"), l["to"].get("id")]
        run, runs = [], []
        for sid in ids:
            if sid in ends:
                if run:
                    runs.append(run)
                run = []
            else:
                run.append(sid)
        if run:
            runs.append(run)
        choices += [(route, run) for run in runs if run]
    if not choices:
        return None
    route, run = r.choice(choices)
    n = min(len(run), r.randint(CLOSURE_MIN, CLOSURE_MAX))
    first = r.randint(0, len(run) - n)
    return route, run[first:first + n]


def main(out):
    table = timetable.Timetable(timetable._read(Path("myapp/testdata/timetable_2017.json.gz")))
    routes = {p["route"] for p in table.patterns}
    plain = cl80.Reference(table)
    rows, began, r = [], time.monotonic(), random.Random(CLOSURE_SEED)
    for n, (cohort, a, b, label, moment, x, y) in enumerate(cl72.sample(), 1):
        ends = set(tr._siblings(x)) | set(tr._siblings(y))

        def plan(suspensions=None):
            with patch("myapp.timetable.current", return_value=table), \
                    patch.object(timetable, "downloads_allowed", return_value=False), \
                    patch.object(planner, "_blocked_stations", return_value=(set(), True)):
                return planner.plan_timed(start=x, goal=y, depart=moment, live=False, table=table, avoid=("bus",),
                                          suspensions=suspensions) or {"options": []}

        closure = pick_closure(plan()["options"], ends, r, routes)
        if closure is None:
            rows.append(cl80.row(cohort, a, b, label, x, y, mode="none", finding="no closure",
                                 detail="the quickest option has no subway ride between the trip's ends"))
            continue
        route, stations = closure
        closed = frozenset(stations)
        where = f"{route} closed at " + ", ".join(f"{tr.station_name(s)} [{s}]" for s in stations)
        best_closed = None
        for variant in VARIANTS:
            shuttle = variant == "shuttle"
            answer = plan({"segments": {route: closed}, "lines": set(),
                           "shuttles": {route: closed} if shuttle else {}})
            options = answer.get("options") or []
            ref = Closed(plain, route, closed, shuttle_connections(table, route, closed) if shuttle else ())
            found = ref.by_rides(x, y, moment)
            checked = cl80.check_forward(variant, cohort, a, b, label, moment, x, y, options, found, ends,
                                         cl80.ok_everywhere)
            extra = []
            for i, o in enumerate(options, 1):
                hit = through(o, route, closed)
                if hit:
                    finding = "through closure" if found else "through closure (only way)"
                    extra.append(cl80.row(cohort, a, b, label, x, y, mode=variant, option=i, finding=finding,
                                          minutes=round((o["arrive_at"] - moment.timestamp()) / 60, 1),
                                          rides=len(cl72.rides(o)), fare=o["fare"]["total"], route=cl72.describe(o),
                                          detail="at " + ", ".join(f"{tr.station_name(s)} [{s}]" for s in hit)))
            running = [o for o in options if not through(o, route, closed)]
            if running and not shuttle:
                best_closed = min(o["arrive_at"] for o in running)  # only trips that really avoid the closure
            if shuttle and options and any(is_shuttle(l) for l in cl72.rides(options[0])) and best_closed is not None \
                    and options[0]["arrive_at"] - best_closed >= SLOW_MINUTES * 60:
                extra.append(cl80.row(cohort, a, b, label, x, y, mode=variant, option=1, finding="shuttle slower",
                                      minutes=round((options[0]["arrive_at"] - moment.timestamp()) / 60, 1),
                                      route=cl72.describe(options[0]),
                                      detail=f"without shuttles: {round((best_closed - moment.timestamp()) / 60, 1)} min"))
            if shuttle:
                used = sum(any(is_shuttle(l) for l in cl72.rides(o)) for o in options)
                extra.append(cl80.row(cohort, a, b, label, x, y, mode=variant, finding="shuttle options",
                                      minutes=used, detail=f"{used} of {len(options)} options ride a shuttle bus"))
            if not options and found:
                checked = [dict(c, finding="no trip") if c["finding"] == "none shown" else c for c in checked]
            rows += [dict(c, detail=(c["detail"] + f" ({where})").strip()) for c in checked + extra]
        if n % 25 == 0:
            print(f"{n} journeys, {time.monotonic() - began:.0f} s", file=sys.stderr)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    return rows


if __name__ == "__main__":
    rows = main(sys.argv[1] if len(sys.argv) > 1 else "planned-closures.csv")
    for mode in VARIANTS:
        for cohort in ("audit", "holdout"):
            mine = [r for r in rows if r["mode"] == mode and r["cohort"] == cohort]
            journeys = {(r["pair"], r["when"], r["start"], r["goal"]) for r in mine}
            shown = {(r["pair"], r["when"], r["start"], r["goal"], r["option"]) for r in mine if r["option"] != "-"}
            counts = defaultdict(set)
            for r in mine:
                if r["finding"] != "shuttle options":
                    counts[r["finding"]].add((r["pair"], r["when"], r["start"], r["goal"], r["option"]))
            print(f"{mode} {cohort}: {len(journeys)} journeys, {len(shown)} options; "
                  + ", ".join(f"{k} {len(v)}" for k, v in sorted(counts.items())))
    print("no closure:", sum(r["finding"] == "no closure" for r in rows))
