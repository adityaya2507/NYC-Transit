"""CL-72: are the options the timed planner shows worth showing?

    python docs/cl72-route-quality/check.py [out.csv]      (from the repository root; offline, about 50 seconds)

Every option of every journey is checked two ways:

  * against the other options shown for the same journey: an option is "dominated" when another one leaves no
    earlier, arrives earlier, and has no more rides, no more walking and no higher fare;
  * against an independent search (a connection scan written for this check, sharing only the planner's inputs:
    trains, walking links, change times) that finds the earliest arrival with at most 1, 2, 3 and 4 rides:
      - "extra change": the search gets there no later with fewer rides;
      - "missing": no option shown with k rides or fewer comes within SLOW_MINUTES of the search's best k-ride trip,
        and the search's trip doesn't walk more than WALK_ALLOWANCE_MINUTES longer than the planner's quickest.

It also lists options that walk more than LONG_WALK_M and options that ride through a station twice (back-tracking).
The sample is seeded: 100 audit journeys (4 per ordered borough pair) and 25 held-out journeys with their own seed,
on the 2017 test timetable, buses left out (CL-73 covers buses). Railroad options are compared with the other options
shown but not with the search, which has no railroads.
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
AUDIT_SEED, HOLDOUT_SEED = 20261229, 20261230
TIMES = [("Wed 08:15", datetime(2017, 7, 12, 8, 15, tzinfo=NY)), ("Wed 13:00", datetime(2017, 7, 12, 13, 0, tzinfo=NY)),
         ("Wed 23:40", datetime(2017, 7, 12, 23, 40, tzinfo=NY)), ("Sat 17:45", datetime(2017, 7, 15, 17, 45, tzinfo=NY))]
BOROUGHS = ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"]
MAX_RIDES = 4
INF = 10 ** 12
WALK = "walk"
FERRY_WALK = "street walk to the ferry"
SLOW_MINUTES = 5  # "missing": the planner's best with as few rides is at least this much later than possible
WALK_ALLOWANCE_MINUTES = 5  # ... unless the quicker way walks this much more
EXTRA_CHANGE_TOLERANCE_S = 60  # "extra change": fewer rides, arriving no more than this later
LONG_WALK_M = 1000
FEWER_RIDES_WORTH_MINUTES = 10  # a trip with fewer rides is worth offering if it arrives at most this much later than the quickest
DOMINANCE_MIN_S = 60  # another option must arrive at least a minute earlier to dominate (rounding)


class Reference:
    """Earliest arrival using at most k rides, k = 1 .. MAX_RIDES, by a round-by-round connection scan."""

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
                out += [(s, s + ferry.CROSSING_SECONDS, r.stops[0], r.stops[1], ("ferry", k, s), r.direction, r.route)
                        for s in r.starts]
            out.sort(key=lambda c: (c[0], c[1]))
            self.days[day] = out
        return self.days[day]

    def by_rides(self, start, goal, moment):
        """{k: (arrival seconds of the service day, steps)} for k = 1 .. MAX_RIDES (absent when unreachable)."""
        day, now = timetable.service_day(moment)
        goals = set(tr._siblings(goal))
        conns = self.connections(day)
        prev = defaultdict(dict)  # station -> {how: (time, steps)}, reachable with at most k-1 rides

        def walk_from(labels, sid, at, steps, mid_trip=True):
            for other, minutes, inside in self.walks.get(sid, ()):
                how = WALK
                if mid_trip and inside is not True and other not in goals:
                    if other != ferry.WHITEHALL:
                        continue  # out on the street and in again costs a second fare: the planner tolls it (router)
                    how = FERRY_WALK  # the Staten Island Ferry has no fare: a street walk to it costs nothing
                t = at + minutes * 60
                if t < labels[other].get(how, (INF,))[0]:
                    labels[other][how] = (t, steps + (("walk", sid, other, minutes),))

        for sid in tr._siblings(start):
            prev[sid][WALK] = (now, ())
        for sid in tr._siblings(start):
            walk_from(prev, sid, now, (), mid_trip=False)
        out, best = {}, (INF, None)
        for k in range(1, MAX_RIDES + 1):
            cur = defaultdict(dict, {s: dict(h) for s, h in prev.items()})
            on = {}
            for dep, arr, a, b, trip, direction, route in conns:
                if dep < now:
                    continue
                if dep >= best[0]:
                    break
                if trip not in on:
                    for how, (at, steps) in prev[a].items():
                        if how == FERRY_WALK and trip[0] != "ferry":
                            continue  # walked in from the street: only the ferry is free to board
                        if at + (0 if how in (WALK, FERRY_WALK) else tr.change_seconds(a, how == direction)) <= dep:
                            on[trip] = (a, steps, dep)
                            break
                    else:
                        continue
                boarded, steps, left = on[trip]
                here = steps + (("ride", route, boarded, b, left, arr),)
                if arr < cur[b].get(direction, (INF,))[0]:
                    cur[b][direction] = (arr, here)
                    if b in goals and arr < best[0]:
                        best = (arr, here)
                    walk_from(cur, b, arr, here)
            for g in goals:  # a walk can also end at a sibling of the goal
                for at, steps in cur[g].values():
                    if at < best[0]:
                        best = (at, steps)
            if best[1] is not None:
                out[k] = best
            prev = cur
        return out


def sample():
    by = defaultdict(list)
    for s in sorted(tr.catalog()["stations"], key=lambda s: str(s["id"])):
        by[s["borough"]].append(s["id"])
    cases = []
    for cohort, seed, times in [("audit", AUDIT_SEED, TIMES), ("holdout", HOLDOUT_SEED, None)]:
        r = random.Random(seed)
        for a in BOROUGHS:
            for b in BOROUGHS:
                for label, moment in (times or [r.choice(TIMES)]):
                    x, y = r.choice(by[a]), r.choice(by[b])
                    while y in tr._siblings(x):
                        y = r.choice(by[b])
                    cases.append((cohort, a, b, label, moment, x, y))
    return cases


def rides(o):
    return [l for l in o["legs"] if l["kind"] == "ride"]


def by_rail(o):
    return any(tr.is_rail(l["route"]) for l in rides(o))


def walk_minutes(o):
    return sum(l.get("minutes") or 0 for l in o["legs"] if l["kind"] in ("walk", "transfer"))


def ride_count(steps):
    return sum(s[0] == "ride" for s in steps)


def next_door(steps, start, goal):
    """Where the search's trip walks from the start to a station outside its complex before the first ride, or from
    the last ride to the goal's complex: "start", "end", "both" or "" (QA3-11's next-door stations)."""
    ride_at = [i for i, s in enumerate(steps) if s[0] == "ride"]
    if not ride_at:
        return ""
    first = steps[ride_at[0]][2] not in set(tr._siblings(start))
    last = steps[ride_at[-1]][3] not in set(tr._siblings(goal))
    return {(True, True): "both", (True, False): "start", (False, True): "end"}.get((first, last), "")


def ref_walk_minutes(steps):
    return sum(s[3] for s in steps if s[0] == "walk")


def dominated_by(o, others):
    for p in others:
        if p is o:
            continue
        if (p["leave_at"] >= o["leave_at"] and p["arrive_at"] <= o["arrive_at"] - DOMINANCE_MIN_S
                and len(rides(p)) <= len(rides(o)) and p["walk_m"] <= o["walk_m"]
                and p["fare"]["total"] <= o["fare"]["total"]):
            return p
    return None


def backtracks(o):
    seen = []
    for l in rides(o):
        ids = [min(map(str, tr._siblings(s["id"]))) for s in l.get("stops", [])]
        seen.append(set(ids))
    for i in range(len(seen)):
        for j in range(i + 1, len(seen)):
            shared = seen[i] & seen[j]
            if len(shared) > 1:  # sharing one station is the change itself
                return True
    return False


def describe(o):
    return " > ".join(f"{l['route']} {l['from']['name']}-{l['to']['name']}" for l in rides(o)) or "walk"


def ref_describe(steps):
    return " > ".join(f"{s[1]} {tr.station_name(s[2])}-{tr.station_name(s[3])}" for s in steps if s[0] == "ride")


def main(out):
    table = timetable.Timetable(timetable._read(Path("myapp/testdata/timetable_2017.json.gz")))
    ref = Reference(table)
    rows = []
    began = time.monotonic()
    for n, (cohort, a, b, label, moment, x, y) in enumerate(sample(), 1):
        with patch("myapp.timetable.current", return_value=table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            answer = planner.plan_timed(start=x, goal=y, depart=moment, live=False, table=table,
                                        avoid=("bus",)) or {"options": []}
        options = answer["options"]
        found = ref.by_rides(x, y, moment)
        midnight = timetable.midnight_epoch(timetable.service_day(moment)[0])
        mins = lambda epoch: round((epoch - moment.timestamp()) / 60, 1)
        ref_min = {k: mins(midnight + v[0]) for k, v in found.items()}
        quickest_walk = min((walk_minutes(o) for o in options), default=0)
        transit = [o for o in options if not by_rail(o)]
        quickest = min((mins(o["arrive_at"]) for o in transit), default=None)
        for k, (at, steps) in sorted(found.items()):  # the search's trip with k rides that the planner lacks
            if ride_count(steps) < k:
                continue  # one more ride doesn't help: not a separate trip (or a walk does it)
            shown = [mins(o["arrive_at"]) for o in transit if len(rides(o)) <= k]
            best_shown = min(shown, default=None)
            worth = quickest is None or ref_min[k] <= quickest + FEWER_RIDES_WORTH_MINUTES
            if (best_shown is None or best_shown - ref_min[k] >= SLOW_MINUTES) and worth \
                    and ref_walk_minutes(steps) <= quickest_walk + WALK_ALLOWANCE_MINUTES:
                rows.append(dict(cohort=cohort, pair=f"{a} → {b}", when=label, start=f"{tr.station_name(x)} [{x}]",
                                 goal=f"{tr.station_name(y)} [{y}]", option="-", finding="missing",
                                 minutes=ref_min[k], rides=k, walk_min=round(ref_walk_minutes(steps), 1), walk_m="",
                                 fare="", route=ref_describe(steps), next_door=next_door(steps, x, y),
                                 detail=f"best shown with {k} rides or fewer: {best_shown if best_shown is not None else 'none'} min; "
                                        f"quickest shown {quickest} min"))
        for i, o in enumerate(options, 1):
            findings = []
            better = dominated_by(o, options)
            if better:
                findings.append(("dominated", f"option {options.index(better) + 1} ({describe(better)}) arrives "
                                              f"{mins(better['arrive_at'])} min with {len(rides(better))} rides, "
                                              f"{better['walk_m']} m walk, ${better['fare']['total']:.2f}"))
            r = len(rides(o))
            if not by_rail(o):
                fewer = [k for k in found if k < r and ride_count(found[k][1]) == k
                         and midnight + found[k][0] <= o["arrive_at"] + EXTRA_CHANGE_TOLERANCE_S]
                if fewer:
                    k = min(fewer)
                    nd = next_door(found[k][1], x, y)
                    findings.append(("extra change", f"{k} rides get there in {ref_min[k]} min: "
                                                     f"{ref_describe(found[k][1])}, walking {ref_walk_minutes(found[k][1]):.1f} min", nd))
            if o["walk_m"] > LONG_WALK_M:
                findings.append(("long walk", f"{o['walk_m']} m"))
            if backtracks(o):
                findings.append(("back-tracking", "rides pass the same stations twice"))
            for finding, detail, *nd in findings or [("ok", "")]:
                rows.append(dict(cohort=cohort, pair=f"{a} → {b}", when=label, start=f"{tr.station_name(x)} [{x}]",
                                 goal=f"{tr.station_name(y)} [{y}]", option=i, finding=finding,
                                 minutes=mins(o["arrive_at"]), rides=r, walk_min=round(walk_minutes(o), 1),
                                 walk_m=o["walk_m"], fare=o["fare"]["total"], route=describe(o),
                                 next_door=nd[0] if nd else "", detail=detail))
        if not options and not found:
            rows.append(dict(cohort=cohort, pair=f"{a} → {b}", when=label, start=f"{tr.station_name(x)} [{x}]",
                             goal=f"{tr.station_name(y)} [{y}]", option="-", finding="no trip (both)", minutes="",
                             rides="", walk_min="", walk_m="", fare="", route="", next_door="", detail=""))
        if n % 25 == 0:
            print(f"{n} journeys, {time.monotonic() - began:.0f} s", file=sys.stderr)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    return rows


if __name__ == "__main__":
    rows = main(sys.argv[1] if len(sys.argv) > 1 else "route-quality.csv")
    for cohort in ("audit", "holdout"):
        mine = [r for r in rows if r["cohort"] == cohort]
        shown = {(r["pair"], r["when"], r["start"], r["goal"], r["option"]) for r in mine if r["option"] != "-"}
        journeys = {(r["pair"], r["when"], r["start"], r["goal"]) for r in mine}
        counts = defaultdict(set)
        for r in mine:
            counts[r["finding"]].add((r["pair"], r["when"], r["start"], r["goal"], r["option"]))
        print(f"{cohort}: {len(journeys)} journeys, {len(shown)} options shown; "
              + ", ".join(f"{k} {len(v)}" for k, v in sorted(counts.items())))
