"""CL-80: are the arrive-by and step-free options the timed planner shows worth showing?

    python docs/cl80-arrive-by-step-free/check.py [out.csv]   (from the repository root; offline, a few minutes)

CL-72 (docs/cl72-route-quality) checked ordinary "leave at" trips. This runs the same seeded journeys three more ways
and checks each option against the others shown and against an independent search written for this check (it shares
only the planner's inputs: trains, walking links, change times, which stations are step-free):

  arrive-by   plan_timed(arrive_by=deadline). The independent search is a reverse connection scan: the LATEST
              departure from the start that still arrives by the deadline, with at most 1, 2, 3 and 4 rides.
                late          an option arrives after the deadline
                missing       no option with k rides or fewer leaves within SLOW_MINUTES of the search's latest k-ride
                              departure (unless that trip walks WALK_ALLOWANCE_MINUTES more)
                extra change  fewer rides leave no more than a minute earlier
                dominated     another option leaves at least a minute later and arrives no later, with no more rides,
                              walking or fare
  step-free   plan_timed(step_free=True, depart=moment). The independent search (CL-72's, forward) may board, get
              off and change only at stations transit.is_step_free says are step-free (or the trip's own ends), with
              the planner's step-free change times.
                not step-free a ride boards or leaves, or a change happens, at a station that isn't step-free
                missing / extra change / dominated as in CL-72
  outage      the same step-free trip, with the elevator at one station of the quickest step-free option out (seeded
              pick; never the trip's own ends). Every option must keep off it; the search is rerun without it.
                uses outage   an option boards, leaves or changes at the station whose elevator is out

Thresholds and the sample are CL-72's, plus a 25-journey after-midnight arrive-by cohort (deadline Thu 00:20).
2017 test timetable, buses left out (CL-73), offline (live=False, downloads off).
"""
import csv
import importlib.util
import os
import random
import sys
import time
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, os.getcwd())
_spec = importlib.util.spec_from_file_location("cl72", Path("docs/cl72-route-quality/check.py"))
cl72 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cl72)  # also sets Django up

from myapp import ferry, planner, timetable  # noqa: E402
from myapp import transit as tr  # noqa: E402

NY = timetable.NEW_YORK
INF, WALK, MAX_RIDES = cl72.INF, cl72.WALK, cl72.MAX_RIDES
SLOW_MINUTES, WALK_ALLOWANCE_MINUTES = cl72.SLOW_MINUTES, cl72.WALK_ALLOWANCE_MINUTES
EXTRA_CHANGE_TOLERANCE_S, DOMINANCE_MIN_S = cl72.EXTRA_CHANGE_TOLERANCE_S, cl72.DOMINANCE_MIN_S
FEWER_RIDES_WORTH_MINUTES = cl72.FEWER_RIDES_WORTH_MINUTES
STREET = "street walk to the ferry"  # reverse of CL-72's FERRY_WALK: from here, walk the street to the boat
MIDNIGHT_SEED = 20261231
MIDNIGHT_DEADLINE = ("Thu 00:20", datetime(2017, 7, 13, 0, 20, tzinfo=NY))
OUTAGE_SEED = 20270101
SECONDS_PER_MINUTE = 60


def ok_everywhere(_sid):
    return True


class Reference(cl72.Reference):
    """CL-72's trains and walks, searched forward (earliest arrival) and in reverse (latest departure), by number of
    rides. With a step-free rule (`usable`), a ride boards and gets off only at a usable station or the trip's own
    ends, and a walk between rides joins two such stations (as `router.raptor` does with `boardable`); trains still
    run through every station."""

    def __init__(self, table, usable=ok_everywhere, change=tr.change_seconds, share=None, walk_extra=0):
        if share is None:
            super().__init__(table)
        else:  # same trains and walks: share the day lists already built
            self.table, self.days, self.walks = share.table, share.days, share.walks
        self.usable, self.change = usable, change
        self.walk_extra = walk_extra  # seconds added to a walk after a ride (the planner's step-free elevator time)

    def rule(self, start, goal):
        starts, goals = set(tr._siblings(start)), set(tr._siblings(goal))
        ends = starts | goals
        return starts, goals, (lambda sid: sid in ends or self.usable(sid))

    def by_rides(self, start, goal, moment):
        """{k: (arrival seconds of the service day, steps)}: earliest arrival with at most k rides (CL-72's scan)."""
        day, now = timetable.service_day(moment)
        starts, goals, keep = self.rule(start, goal)
        conns = self.connections(day)
        prev = defaultdict(dict)

        def walk_from(labels, sid, at, steps, mid_trip=True):
            for other, minutes, inside in self.walks.get(sid, ()):
                if not (keep(sid) and keep(other)):
                    continue
                how = WALK
                if mid_trip and inside is not True and other not in goals:
                    if other != ferry.WHITEHALL:
                        continue  # out on the street and in again costs a second fare
                    how = cl72.FERRY_WALK
                t = at + minutes * SECONDS_PER_MINUTE + (self.walk_extra if mid_trip else 0)
                if t < labels[other].get(how, (INF,))[0]:
                    labels[other][how] = (t, steps + (("walk", sid, other, minutes),))

        for sid in starts:
            prev[sid][WALK] = (now, ())
        for sid in starts:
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
                    if not keep(a):
                        continue
                    for how, (at, steps) in prev[a].items():
                        if how == cl72.FERRY_WALK and trip[0] != "ferry":
                            continue
                        if at + (0 if how in (WALK, cl72.FERRY_WALK) else self.change(a, how == direction)) <= dep:
                            on[trip] = (a, steps, dep)
                            break
                    else:
                        continue
                if not keep(b):
                    continue  # rides on through; can't get off here
                boarded, steps, left = on[trip]
                here = steps + (("ride", route, boarded, b, left, arr),)
                if arr < cur[b].get(direction, (INF,))[0]:
                    cur[b][direction] = (arr, here)
                    if b in goals and arr < best[0]:
                        best = (arr, here)
                    walk_from(cur, b, arr, here)
            for g in goals:
                for at, steps in cur[g].values():
                    if at < best[0] and steps:
                        best = (at, steps)
            if best[1] is not None:
                out[k] = best
            prev = cur
        return out

    def latest_by_rides(self, start, goal, deadline, window=planner.ARRIVE_BY_WINDOW_SECONDS):
        """({k: (departure seconds of the service day, steps)}, that day's midnight epoch): the latest departure from
        `start` that reaches `goal` by `deadline` with at most k rides. The day is the planner's: the one the
        window's earliest moment is in."""
        day = timetable.service_day(deadline - timedelta(seconds=window))[0]
        target = int(deadline.timestamp()) - timetable.midnight_epoch(day)
        starts, goals, keep = self.rule(start, goal)
        conns = [c for c in self.connections(day) if c[0] <= target]
        prev = defaultdict(dict)  # station -> {how: (latest time to be there, steps from there)}
        for g in goals:
            prev[g][WALK] = (target, ())
            for other, minutes, _inside in self.walks.get(g, ()):  # the last walk may use the street
                t = target - minutes * SECONDS_PER_MINUTE - self.walk_extra
                if other not in goals and keep(other) and t > prev[other].get(WALK, (-INF,))[0]:
                    prev[other][WALK] = (t, (("walk", other, g, minutes),))

        def leave_from(labels):
            """Latest departure from the start: board right there, or walk (any way) to the boarding station."""
            best = (-INF, None)
            for s in starts:
                for how, (t, steps) in labels[s].items():
                    if how not in (WALK, STREET) and t > best[0]:
                        best = (t, steps)
                for other, minutes, _inside in self.walks.get(s, ()):
                    if not keep(other):
                        continue
                    for how, (t, steps) in labels[other].items():
                        if how not in (WALK, STREET) and t - minutes * SECONDS_PER_MINUTE > best[0]:
                            best = (t - minutes * SECONDS_PER_MINUTE, (("walk", s, other, minutes),) + steps)
            return best

        def walk_into(labels, sid, at, steps, is_ferry):
            """To board at `sid` by `at`: who can walk here between rides (inside, or the street to the boat)."""
            for other, minutes, inside in self.walks.get(sid, ()):
                if not keep(other):
                    continue
                if inside is True:
                    how = WALK
                elif sid == ferry.WHITEHALL and is_ferry:
                    how = STREET
                else:
                    continue  # out on the street and in again costs a second fare
                t = at - minutes * SECONDS_PER_MINUTE - self.walk_extra
                if t > labels[other].get(how, (-INF,))[0]:
                    labels[other][how] = (t, (("walk", other, sid, minutes),) + steps)

        out, best = {}, (-INF, None)
        for k in range(1, MAX_RIDES + 1):
            cur = defaultdict(dict, {s: dict(h) for s, h in prev.items()})
            off = {}  # trip -> (where it's left, steps from there, arrival there)
            for dep, arr, a, b, trip, direction, route in reversed(conns):
                if dep <= best[0]:
                    break
                is_ferry = trip[0] == "ferry"
                if trip not in off and keep(b) and arr <= target:
                    for how, (t, steps) in prev[b].items():
                        need = 0 if how in (WALK, STREET) else self.change(b, how[0] == direction)
                        if arr + need <= t:
                            off[trip] = (b, steps, arr)
                            break
                if trip not in off or not keep(a):
                    continue
                left, steps, arrive = off[trip]
                here = (("ride", route, a, left, dep, arrive),) + steps
                key = (direction, is_ferry)
                if dep > cur[a].get(key, (-INF,))[0]:
                    cur[a][key] = (dep, here)
                    walk_into(cur, a, dep, here, is_ferry)
            found = leave_from(cur)
            if found[0] > best[0]:
                best = found
            if best[1] is not None:
                out[k] = best
            prev = cur
        return out, timetable.midnight_epoch(day)


def rides(o):
    return cl72.rides(o)


def ride_count(steps):
    return cl72.ride_count(steps)


def stops_used(o):
    """Stations where an option boards, gets off or changes (ride ends and the ends of walks between rides)."""
    used = []
    for l in o["legs"]:
        if l["kind"] == "ride":
            used += [l["from"].get("id"), l["to"].get("id")]
    return [s for s in used if s]


def bad_stops(o, ends, usable):
    return sorted({str(s) for s in stops_used(o) if s not in ends and not usable(s)}, key=str)


def row(cohort, a, b, label, x, y, **kw):
    base = dict(mode="", cohort=cohort, pair=f"{a} → {b}", when=label, start=f"{tr.station_name(x)} [{x}]",
                goal=f"{tr.station_name(y)} [{y}]", option="-", finding="", minutes="", rides="", walk_min="",
                walk_m="", fare="", route="", next_door="", detail="")
    base.update(kw)
    return base


def check_forward(mode, cohort, a, b, label, moment, x, y, options, found, ends, usable, outage=None):
    """CL-72's leave-at checks on a step-free answer, plus the step-free and outage rules."""
    out = []
    midnight = timetable.midnight_epoch(timetable.service_day(moment)[0])
    mins = lambda epoch: round((epoch - moment.timestamp()) / 60, 1)
    ref_min = {k: mins(midnight + v[0]) for k, v in found.items()}
    quickest_walk = min((cl72.walk_minutes(o) for o in options), default=0)
    transit = [o for o in options if not cl72.by_rail(o)]
    quickest = min((mins(o["arrive_at"]) for o in transit), default=None)
    for k, (_at, steps) in sorted(found.items()):
        if ride_count(steps) < k:
            continue
        best_shown = min((mins(o["arrive_at"]) for o in transit if len(rides(o)) <= k), default=None)
        worth = quickest is None or ref_min[k] <= quickest + FEWER_RIDES_WORTH_MINUTES
        if (best_shown is None or best_shown - ref_min[k] >= SLOW_MINUTES) and worth \
                and cl72.ref_walk_minutes(steps) <= quickest_walk + WALK_ALLOWANCE_MINUTES:
            out.append(row(cohort, a, b, label, x, y, mode=mode, finding="missing", minutes=ref_min[k], rides=k,
                           walk_min=round(cl72.ref_walk_minutes(steps), 1), route=cl72.ref_describe(steps),
                           next_door=cl72.next_door(steps, x, y),
                           detail=f"best shown with {k} rides or fewer: "
                                  f"{best_shown if best_shown is not None else 'none'} min; quickest shown {quickest} min"))
    for i, o in enumerate(options, 1):
        findings = []
        better = cl72.dominated_by(o, options)
        if better:
            findings.append(("dominated", f"option {options.index(better) + 1} ({cl72.describe(better)})"))
        r = len(rides(o))
        if not cl72.by_rail(o):
            fewer = [k for k in found if k < r and ride_count(found[k][1]) == k
                     and midnight + found[k][0] <= o["arrive_at"] + EXTRA_CHANGE_TOLERANCE_S]
            if fewer:
                k = min(fewer)
                findings.append(("extra change", f"{k} rides get there in {ref_min[k]} min: "
                                                 f"{cl72.ref_describe(found[k][1])}", cl72.next_door(found[k][1], x, y)))
        bad = bad_stops(o, ends, usable)
        if bad:
            findings.append(("not step-free", "at " + ", ".join(f"{tr.station_name(s)} [{s}]" for s in bad)))
        if outage is not None and outage in {str(s) for s in stops_used(o)}:
            findings.append(("uses outage", f"{tr.station_name(outage)} [{outage}]"))
        for finding, detail, *nd in findings or [("ok", "")]:
            out.append(row(cohort, a, b, label, x, y, mode=mode, option=i, finding=finding,
                           minutes=mins(o["arrive_at"]), rides=r, walk_min=round(cl72.walk_minutes(o), 1),
                           walk_m=o["walk_m"], fare=o["fare"]["total"], route=cl72.describe(o),
                           next_door=nd[0] if nd else "", detail=detail))
    if not options:
        out.append(row(cohort, a, b, label, x, y, mode=mode, finding="no trip (both)" if not found else "none shown",
                       detail="" if not found else f"search: {cl72.ref_describe(found[min(found)][1])}"))
    return out


def check_arrive_by(cohort, a, b, label, deadline, x, y, answer, latest, midnight):
    out = []
    options = answer.get("options") or []
    mins = lambda epoch: round((deadline.timestamp() - epoch) / 60, 1)  # minutes before the deadline
    ref_min = {k: mins(midnight + v[0]) for k, v in latest.items()}
    transit = [o for o in options if not cl72.by_rail(o)]
    latest_shown = min((mins(o["leave_at"]) for o in transit), default=None)
    quickest_walk = min((cl72.walk_minutes(o) for o in options), default=0)
    for k, (_t, steps) in sorted(latest.items()):
        if ride_count(steps) < k:
            continue
        best_shown = min((mins(o["leave_at"]) for o in transit if len(rides(o)) <= k), default=None)
        worth = latest_shown is None or ref_min[k] <= latest_shown + FEWER_RIDES_WORTH_MINUTES  # leaves at most that much earlier
        if (best_shown is None or best_shown - ref_min[k] >= SLOW_MINUTES) and worth \
                and cl72.ref_walk_minutes(steps) <= quickest_walk + WALK_ALLOWANCE_MINUTES:
            out.append(row(cohort, a, b, label, x, y, mode="arrive-by", finding="missing", minutes=ref_min[k], rides=k,
                           walk_min=round(cl72.ref_walk_minutes(steps), 1), route=cl72.ref_describe(steps),
                           next_door=cl72.next_door(steps, x, y),
                           detail=f"leaves {ref_min[k]} min before the deadline; latest shown with {k} rides or fewer: "
                                  f"{best_shown if best_shown is not None else 'none'} min before"))
    for i, o in enumerate(options, 1):
        findings = []
        if o["arrive_at"] > deadline.timestamp() and not answer.get("arrive_by_missed"):
            findings.append(("late", f"arrives {round((o['arrive_at'] - deadline.timestamp()) / 60, 1)} min after"))
        for p in options:
            if p is not o and p["leave_at"] >= o["leave_at"] + DOMINANCE_MIN_S and p["arrive_at"] <= o["arrive_at"] \
                    and len(rides(p)) <= len(rides(o)) and p["walk_m"] <= o["walk_m"] \
                    and p["fare"]["total"] <= o["fare"]["total"]:
                findings.append(("dominated", f"option {options.index(p) + 1} ({cl72.describe(p)}) leaves "
                                              f"{mins(p['leave_at'])} min before"))
                break
        r = len(rides(o))
        if not cl72.by_rail(o):
            fewer = [k for k in latest if k < r and ride_count(latest[k][1]) == k
                     and midnight + latest[k][0] >= o["leave_at"] - EXTRA_CHANGE_TOLERANCE_S]
            if fewer:
                k = min(fewer)
                findings.append(("extra change", f"{k} rides leave {ref_min[k]} min before: "
                                                 f"{cl72.ref_describe(latest[k][1])}", cl72.next_door(latest[k][1], x, y)))
        if o["walk_m"] > cl72.LONG_WALK_M:
            findings.append(("long walk", f"{o['walk_m']} m"))
        for finding, detail, *nd in findings or [("ok", "")]:
            out.append(row(cohort, a, b, label, x, y, mode="arrive-by", option=i, finding=finding,
                           minutes=mins(o["leave_at"]), rides=r, walk_min=round(cl72.walk_minutes(o), 1),
                           walk_m=o["walk_m"], fare=o["fare"]["total"], route=cl72.describe(o),
                           next_door=nd[0] if nd else "", detail=detail))
    if not options:
        out.append(row(cohort, a, b, label, x, y, mode="arrive-by",
                       finding="no trip (both)" if not latest else "none shown",
                       detail="" if not latest else f"search: {cl72.ref_describe(latest[max(latest)][1])}"))
    return out


def midnight_sample():
    by = defaultdict(list)
    for s in sorted(tr.catalog()["stations"], key=lambda s: str(s["id"])):
        by[s["borough"]].append(s["id"])
    r, cases = random.Random(MIDNIGHT_SEED), []
    for a in cl72.BOROUGHS:
        for b in cl72.BOROUGHS:
            x, y = r.choice(by[a]), r.choice(by[b])
            while y in tr._siblings(x):
                y = r.choice(by[b])
            cases.append(("midnight", a, b, MIDNIGHT_DEADLINE[0], MIDNIGHT_DEADLINE[1], x, y))
    return cases


def outage_pick(options, ends, r):
    """One station (not an end) where the quickest step-free option boards, gets off or changes, or None."""
    if not options:
        return None
    quickest = min(options, key=lambda o: o["arrive_at"])
    middle = sorted({str(s) for s in stops_used(quickest) if s not in ends and not tr.is_rail(str(s))})
    return r.choice(middle) if middle else None


def main(out):
    table = timetable.Timetable(timetable._read(Path("myapp/testdata/timetable_2017.json.gz")))
    plain = Reference(table)
    plain_change = tr.change_seconds  # the planner's step-free rule, on the unpatched change time
    step_free_change = lambda sid, same: plain_change(sid, same) + (
        tr.STEP_FREE_CHANGE_SECONDS if plain_change(sid, same) > tr.CROSS_PLATFORM_SECONDS else 0)
    free = Reference(table, usable=tr.is_step_free, change=step_free_change, share=plain,
                     walk_extra=tr.STEP_FREE_CHANGE_SECONDS)
    rows, began = [], time.monotonic()
    outage_r = random.Random(OUTAGE_SEED)
    cases = cl72.sample() + midnight_sample()
    for n, (cohort, a, b, label, moment, x, y) in enumerate(cases, 1):
        ends = set(tr._siblings(x)) | set(tr._siblings(y))
        with patch("myapp.timetable.current", return_value=table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "_blocked_stations", return_value=(set(), True)):
            answer = planner.plan_timed(start=x, goal=y, arrive_by=moment, live=False, table=table,
                                        avoid=("bus",)) or {"options": []}
            latest, midnight = plain.latest_by_rides(x, y, moment)
            rows += check_arrive_by(cohort, a, b, label, moment, x, y, answer, latest, midnight)
            if cohort == "midnight":
                continue  # the after-midnight cohort is for arrive-by only
            sf = planner.plan_timed(start=x, goal=y, depart=moment, live=False, table=table, step_free=True,
                                    avoid=("bus",)) or {"options": []}
            options = sf["options"]
            rows += check_forward("step-free", cohort, a, b, label, moment, x, y, options,
                                  free.by_rides(x, y, moment), ends, tr.is_step_free)
        out_sid = outage_pick(options, ends, outage_r)
        if out_sid is not None:
            usable = lambda sid, o=out_sid: tr.is_step_free(sid) and str(sid) != o
            with patch("myapp.timetable.current", return_value=table), \
                    patch.object(timetable, "downloads_allowed", return_value=False), \
                    patch.object(planner, "_blocked_stations", return_value=({out_sid}, True)):
                blocked = planner.plan_timed(start=x, goal=y, depart=moment, live=False, table=table, step_free=True,
                                             avoid=("bus",)) or {"options": []}
            ref = Reference(table, usable=usable, change=step_free_change, share=plain,
                            walk_extra=tr.STEP_FREE_CHANGE_SECONDS)
            rows += [dict(r, detail=(r["detail"] + f" (elevator out at {tr.station_name(out_sid)} [{out_sid}])").strip())
                     for r in check_forward("outage", cohort, a, b, label, moment, x, y, blocked["options"],
                                            ref.by_rides(x, y, moment), ends, usable, outage=out_sid)]
        if n % 25 == 0:
            print(f"{n} journeys, {time.monotonic() - began:.0f} s", file=sys.stderr)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    return rows


if __name__ == "__main__":
    rows = main(sys.argv[1] if len(sys.argv) > 1 else "arrive-by-step-free.csv")
    for mode in ("arrive-by", "step-free", "outage"):
        for cohort in ("audit", "holdout", "midnight"):
            mine = [r for r in rows if r["mode"] == mode and r["cohort"] == cohort]
            if not mine:
                continue
            journeys = {(r["pair"], r["when"], r["start"], r["goal"]) for r in mine}
            shown = {(r["pair"], r["when"], r["start"], r["goal"], r["option"]) for r in mine if r["option"] != "-"}
            counts = defaultdict(set)
            for r in mine:
                counts[r["finding"]].add((r["pair"], r["when"], r["start"], r["goal"], r["option"]))
            print(f"{mode} {cohort}: {len(journeys)} journeys, {len(shown)} options; "
                  + ", ".join(f"{k} {len(v)}" for k, v in sorted(counts.items())))
