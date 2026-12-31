"""CL-93: CL-72's route-quality check for door-to-door trips with buses on.

    python docs/cl93-multimodal/check.py [out.csv]      (from the root of the tree to check; offline, a few minutes)

CL-72, CL-80, CL-83 and CL-92 plan station to station with buses left out. Here every journey goes from one street
place to another (the corner of a bus stop in each borough), buses on, as a rider typing two addresses does. Every
option shown is checked, as in CL-72:

  * against the other options for the same journey ("dominated": leaves no earlier, arrives a minute or more
    earlier, no more rides, no more walking, no higher fare);
  * against an independent search written for this check (a round-by-round connection scan over the subway, the
    Staten Island Ferry and EVERY bus pattern with a stop within REF_BUS_NEAR_M of either end, sharing only the
    planner's inputs: trains, buses, walking speed, station walks, change times), which finds the earliest arrival
    with at most 1 .. MAX_RIDES rides:
      - "extra change": the search gets there no later with fewer rides;
      - "missing": nothing shown with k rides or fewer comes within SLOW_MINUTES of the search's best k-ride trip,
        that trip is worth offering (at most FEWER_RIDES_WORTH_MINUTES after the quickest shown) and it doesn't walk
        more than WALK_ALLOWANCE_MINUTES longer than the planner's least-walking option.
  * long walks and back-tracking, as in CL-72.

The search is wider than the planner on purpose: every station within transit.START_RADIUS_KM of an end (the planner
takes the nearest START_CHOICES), every bus stop within REF_BUS_NEAR_M (the planner takes buses.NEAR_END_STOPS
within buses.NEAR_END_METRES), and no cap on bus patterns. So "missing" also catches a better trip the planner's
shortlists cut off. It doesn't model fares (a street walk between two subway stations is still not allowed mid-trip,
as in CL-72), express-bus premiums or buses that stop near neither end.

The subway is the 2017 test timetable with its services' dates moved to cover 2026-27 (weekday, Saturday and Sunday
patterns unchanged), so that it runs on the same days as the bundled bus timetable (myapp/data/bus.json.gz,
8 Oct 2026 - 2 Jan 2027). The two timetables were never published together: this checks the planner's search, not
real December 2026 service. LIRR, Metro-North and NYC Ferry options are compared with the other options only.
"""
import bisect
import csv
import heapq
import importlib.util
import random
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

CL72 = Path(__file__).resolve().parent.parent / "cl72-route-quality" / "check.py"
spec = importlib.util.spec_from_file_location("cl72_check", CL72)
cl72 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cl72)  # sets Django up from the current directory

from myapp import buses as bus  # noqa: E402
from myapp import ferry, landmass, nycferry, planner, timetable  # noqa: E402
from myapp import transit as tr  # noqa: E402

NY = timetable.NEW_YORK
AUDIT_SEED, HOLDOUT_SEED = 20261233, 20261234
TIMES = [("Wed 08:15", datetime(2026, 12, 16, 8, 15, tzinfo=NY)), ("Wed 13:00", datetime(2026, 12, 16, 13, 0, tzinfo=NY)),
         ("Wed 23:40", datetime(2026, 12, 16, 23, 40, tzinfo=NY)), ("Sat 17:45", datetime(2026, 12, 19, 17, 45, tzinfo=NY))]
SHIFTED_START, SHIFTED_END = "20260101", "20271231"  # the 2017 subway services, moved to run beside the buses
BOROUGHS = cl72.BOROUGHS
MAX_RIDES = 5  # a bus at each end and up to three trains or ferries between
INF = cl72.INF
WALK, BUS_WALK = cl72.WALK, "walk to or from a bus stop"
FERRY_WALK = cl72.FERRY_WALK
SLOW_MINUTES = cl72.SLOW_MINUTES
WALK_ALLOWANCE_MINUTES = cl72.WALK_ALLOWANCE_MINUTES
EXTRA_CHANGE_TOLERANCE_S = cl72.EXTRA_CHANGE_TOLERANCE_S
FEWER_RIDES_WORTH_MINUTES = cl72.FEWER_RIDES_WORTH_MINUTES
LONG_WALK_M = 2000  # door to door: both ends are walked, so twice CL-72's station-to-station 1,000 m
REF_BUS_NEAR_M = 1000  # the search boards or leaves a bus at any stop this close to an end
MIN_TRIP_KM = 1.5  # two ends at least this far apart (closer is a walk)
BUS_WINDOW_S = 4 * 3600  # bus departures considered after the leave-at time


def shifted_timetable():
    raw = timetable._read(Path("myapp/testdata/timetable_2017.json.gz"))
    for s in raw["services"].values():
        s["start"], s["end"], s["add"], s["remove"] = SHIFTED_START, SHIFTED_END, [], []
    return timetable.Timetable(raw)


class Reference(cl72.Reference):
    """Earliest arrival from a place to a place with at most k rides, subway + SIR ferry + buses near the ends."""

    def __init__(self, table, schedule):
        super().__init__(table)
        self.bus = schedule

    def _end(self, point):
        """[(node, walk seconds)] for every station within START_RADIUS_KM (to its nearest entrance) and every bus
        stop within REF_BUS_NEAR_M of the point, on the same land."""
        out = []
        stations = [s for s in tr._stations().values() if "lat" in s and s["id"] not in tr.rail_stations()]
        stations = landmass.nearest_shore(point, stations, lambda s: (s["lat"], s["lon"]))
        for s in stations:
            if tr.distance_km(point, (s["lat"], s["lon"])) > tr.START_RADIUS_KM + 0.5:
                continue
            km = tr.nearest_entrance(s["id"], point, False)[1]
            if km <= tr.START_RADIUS_KM:
                out.append((s["id"], tr.walk_minutes(km) * 60))
        stops = landmass.nearest_shore(point, self.bus.near(point, REF_BUS_NEAR_M), lambda f: self.bus.stops[f[1]][1:3])
        out += [(bus.node(sid), planner._walk_minutes_m(d) * 60) for d, sid in stops]
        return out

    def _buses(self, day, now, ends):
        """Bus connections and walks for the patterns stopping near either end."""
        near_stops = {n[len(bus.NODE_PREFIX):] for n, _ in ends if bus.is_node(n)}
        chosen = sorted({pi for sid in near_stops for pi in self.bus.at_stop.get(sid, ())})
        conns, used = [], set()
        for pi in chosen:
            p = self.bus.patterns[pi]
            starts = self.bus.starts(pi, day)
            if not starts:
                continue
            run = p.offsets[-1]
            nodes = [bus.node(x) for x in p.stops]
            for s in starts[bisect.bisect_left(starts, now - run):bisect.bisect_right(starts, now + BUS_WINDOW_S)]:
                for u in range(len(nodes) - 1):
                    if s + p.offsets[u] < now or u in p.no_pickup:
                        continue
                    for v in (u + 1,):
                        if v in p.no_dropoff:
                            # can't get off here: ride on to the next stop that lets off, as one connection
                            w = v
                            while w < len(nodes) - 1 and w in p.no_dropoff:
                                w += 1
                            if w in p.no_dropoff:
                                continue
                            v = w
                        conns.append((s + p.offsets[u], s + p.offsets[v], nodes[u], nodes[v], ("bus", pi, s), p.dir,
                                      p.route))
                used.update(nodes)
        conns.sort(key=lambda c: (c[0], c[1]))
        walks = defaultdict(list)
        for n in used:
            _, lat, lon = self.bus.stops[n[len(bus.NODE_PREFIX):]]
            for station, d in planner._stations_near((lat, lon), bus.TO_SUBWAY_METRES):
                m = planner._walk_minutes_m(d)
                walks[n].append((station, m, "bus"))
                walks[station].append((n, m, "bus"))
            for d, other in self.bus.near((lat, lon), bus.BUS_TO_BUS_METRES):
                o = bus.node(other)
                if o != n and o in used:
                    walks[n].append((o, planner._walk_minutes_m(d), "bus"))
        return conns, walks

    def by_rides(self, origin, dest, moment, express=True):
        """{k: (arrival seconds of the service day, steps)} for k = 1 .. MAX_RIDES (absent when unreachable).
        express=False: local buses only (an express bus costs a premium fare, and the planner offers it apart)."""
        day, now = timetable.service_day(moment)
        starts, goal_walk = self._end(origin), dict(self._end(dest))
        bus_conns, bus_walks = self._buses(day, now, starts + list(goal_walk.items()))
        if not express:
            bus_conns = [c for c in bus_conns if not bus.is_express(c[6])]
        subway = self.connections(day)
        subway = subway[bisect.bisect_left(subway, (now,)):]
        walks = self.walks

        def walk_from(labels, sid, at, steps):
            links = list(walks.get(sid, ())) + bus_walks.get(sid, [])
            for other, minutes, inside in links:
                how = WALK
                if inside == "bus":
                    how = BUS_WALK  # bus <-> subway and bus <-> bus: a free transfer on the street
                elif inside is not True:
                    if other != ferry.WHITEHALL:
                        continue  # out on the street and in again: a second fare (as CL-72)
                    how = FERRY_WALK
                t = at + minutes * 60
                if t < labels[other].get(how, (INF,))[0]:
                    labels[other][how] = (t, steps + (("walk", sid, other, minutes),))

        prev = defaultdict(dict)
        for n, secs in starts:
            t = now + secs
            if t < prev[n].get(WALK, (INF,))[0]:
                prev[n][WALK] = (t, (("walk", "start", n, secs / 60),))
        out, best = {}, (INF, None)
        for k in range(1, MAX_RIDES + 1):
            cur = defaultdict(dict, {s: dict(h) for s, h in prev.items()})
            on = {}
            for dep, arr, a, b, trip, direction, route in heapq.merge(subway, bus_conns, key=lambda c: (c[0], c[1])):
                if dep >= best[0]:
                    break
                if trip not in on:
                    for how, (at, steps) in prev[a].items():
                        if how == FERRY_WALK and trip[0] != "ferry":
                            continue
                        walked = how in (WALK, FERRY_WALK, BUS_WALK)
                        if at + (0 if walked else tr.change_seconds(a, how == direction)) <= dep:
                            on[trip] = (a, steps, dep)
                            break
                    else:
                        continue
                boarded, steps, left = on[trip]
                here = steps + (("ride", route, boarded, b, left, arr, direction),)
                if arr < cur[b].get(direction, (INF,))[0]:
                    cur[b][direction] = (arr, here)
                    if b in goal_walk and arr + goal_walk[b] < best[0]:
                        best = (arr + goal_walk[b], here + (("walk", b, "goal", goal_walk[b] / 60),))
                    walk_from(cur, b, arr, here)
            if best[1] is not None:
                out[k] = best
            prev = cur
        return out


def shortlist(point, eligible):
    """What the planner itself considers at one end, from the tree being checked: the stations it starts from or ends
    at (transit.access_points) and the bus stops its own _bus_extras returned for this trip (`eligible`: the nodes,
    with each tree's own stop selection: 12 within 650 m on main, CL-73's up to 36 within 900 m on the queue)."""
    return {sid for sid, _ in tr.access_points(None, point, skip=tr.rail_stations())} | set(eligible)


def outside(steps, start_list, goal_list, lines):
    """What the search's trip uses that the planner doesn't consider: "start" / "end" (a station or bus stop off its
    shortlist at that end), "bus" (a bus line and direction with no pattern among those the planner actually passed
    to its search for this trip, after its service windows and caps), joined by "+"; "" if none."""
    first = next((s[2] for s in steps if s[0] == "walk" and s[1] == "start"), None)
    last = next((s[1] for s in steps if s[0] == "walk" and s[2] == "goal"), None)
    where = []
    if first is not None and first not in start_list:
        where.append("start")
    if last is not None and last not in goal_list:
        where.append("end")
    if any(s[0] == "ride" and bus.is_node(s[2]) and (s[1], s[6]) not in lines for s in steps):
        where.append("bus")
    return "+".join(where)


def borough_of(point):
    best = min((tr.distance_km(point, (s["lat"], s["lon"])), s.get("borough")) for s in tr.catalog()["stations"]
               if "lat" in s and s.get("borough"))
    return best[1]


def sample(schedule):
    by = defaultdict(list)
    for sid in sorted(schedule.stops):
        if sid not in schedule.at_stop:
            continue
        _, lat, lon = schedule.stops[sid]
        by[borough_of((lat, lon))].append(sid)
    cases = []
    for cohort, seed, times in [("audit", AUDIT_SEED, TIMES), ("holdout", HOLDOUT_SEED, None)]:
        r = random.Random(seed)
        for a in BOROUGHS:
            for b in BOROUGHS:
                for label, moment in (times or [r.choice(TIMES)]):
                    while True:
                        x, y = r.choice(by[a]), r.choice(by[b])
                        px, py = schedule.stops[x][1:3], schedule.stops[y][1:3]
                        if tr.distance_km(px, py) >= MIN_TRIP_KM:
                            break
                    cases.append((cohort, a, b, label, moment, x, y))
    return cases


def rides(o):
    return cl72.rides(o)


def modes(o):
    return {l.get("mode") or "subway" for l in rides(o)}


def other_mode(o):
    """LIRR, Metro-North or NYC Ferry: the search has none of these."""
    return any(tr.is_rail(l["route"]) or nycferry.is_route(l["route"]) for l in rides(o))


def ride_count(steps):
    return cl72.ride_count(steps)


def ref_walk_minutes(steps):
    return sum(s[3] for s in steps if s[0] == "walk")


def ref_describe(steps):
    def name(n):
        return bus_name(n) if bus.is_node(n) else tr.station_name(n)
    return " > ".join(f"{s[1]} {name(s[2])}-{name(s[3])}" for s in steps if s[0] == "ride")


_schedule = None


def bus_name(n):
    return _schedule.stops[n[len(bus.NODE_PREFIX):]][0]


def backtracks(o):
    """CL-72's back-tracking test on the train rides (bus stops have no station id: a bus can't be compared)."""
    return cl72.backtracks({"legs": [l for l in rides(o) if all(st.get("id") for st in l.get("stops", []))]})


def describe(o):
    return " > ".join(f"{l['route']} {l['from']['name']}-{l['to']['name']}" for l in rides(o)) or "walk"


def main(out):
    global _schedule
    table = shifted_timetable()
    _schedule = schedule = bus.current(wait_seconds=60)
    if schedule is None:
        sys.exit("no bus timetable")
    ref = Reference(table, schedule)
    real_bus_extras = planner._bus_extras
    rows = []
    began = time.monotonic()
    for n, (cohort, a, b, label, moment, x, y) in enumerate(sample(schedule), 1):
        px, py = schedule.stops[x][1:3], schedule.stops[y][1:3]
        seen = []  # what the planner's own _bus_extras gave its search for this trip

        def recording(*args, **kwargs):
            extras = real_bus_extras(*args, **kwargs)
            if extras is not None:
                seen.append(extras)
            return extras
        with patch("myapp.timetable.current", return_value=table), \
                patch.object(timetable, "downloads_allowed", return_value=False), \
                patch.object(planner, "_bus_extras", recording):
            answer = planner.plan_timed(location=px, goal_point=py, depart=moment, live=False, table=table) \
                or {"options": []}
        options = answer["options"]
        found = ref.by_rides(px, py, moment, express=False)
        extras = seen[0] if seen else ([], [], {}, {})
        lines = {(r.route, r.direction) for r in extras[0]}
        lists = (shortlist(px, [n for n, _ in extras[1]]), shortlist(py, list(extras[2])), lines)
        with_express = ref.by_rides(px, py, moment)
        midnight = timetable.midnight_epoch(timetable.service_day(moment)[0])
        mins = lambda epoch: round((epoch - moment.timestamp()) / 60, 1)
        ref_min = {k: mins(midnight + v[0]) for k, v in found.items()}
        least_walk = min((cl72.walk_minutes(o) for o in options), default=0)
        searchable = [o for o in options if not other_mode(o)]
        quickest = min((mins(o["arrive_at"]) for o in searchable), default=None)
        base = dict(cohort=cohort, pair=f"{a} → {b}", when=label, start=f"{schedule.stops[x][0]} [{x}]",
                    goal=f"{schedule.stops[y][0]} [{y}]")
        for k, (at, steps) in sorted(found.items()):
            if ride_count(steps) < k:
                continue
            shown = [mins(o["arrive_at"]) for o in searchable if len(rides(o)) <= k]
            best_shown = min(shown, default=None)
            worth = quickest is None or ref_min[k] <= quickest + FEWER_RIDES_WORTH_MINUTES
            if (best_shown is None or best_shown - ref_min[k] >= SLOW_MINUTES) and worth \
                    and ref_walk_minutes(steps) <= least_walk + WALK_ALLOWANCE_MINUTES:
                rows.append(dict(base, option="-", finding="missing", minutes=ref_min[k], rides=k,
                                 walk_min=round(ref_walk_minutes(steps), 1), walk_m="", fare="", modes="",
                                 route=ref_describe(steps), outside=outside(steps, *lists),
                                 detail=f"best shown with {k} rides or fewer: "
                                        f"{best_shown if best_shown is not None else 'none'} min; quickest shown {quickest} min"))
        # An express bus the search finds much quicker than anything shown with as few rides, express or not
        fastest_local = min((v[0] for v in found.values()), default=INF)
        for k, (at, steps) in sorted(with_express.items()):
            if ride_count(steps) < k or not any(s[0] == "ride" and bus.is_express(s[1]) for s in steps):
                continue
            if at > fastest_local - SLOW_MINUTES * 60:
                continue  # not clearly quicker than the local-bus trips
            shown = [mins(o["arrive_at"]) for o in searchable if len(rides(o)) <= k]
            best_shown = min(shown, default=None)
            em = mins(midnight + at)
            if (best_shown is None or best_shown - em >= SLOW_MINUTES) \
                    and ref_walk_minutes(steps) <= least_walk + WALK_ALLOWANCE_MINUTES:
                rows.append(dict(base, option="-", finding="express bus missing", minutes=em, rides=k,
                                 walk_min=round(ref_walk_minutes(steps), 1), walk_m="", fare="", modes="",
                                 route=ref_describe(steps), outside=outside(steps, *lists),
                                 detail=f"best shown with {k} rides or fewer: "
                                        f"{best_shown if best_shown is not None else 'none'} min; quickest shown {quickest} min"))
                break
        for i, o in enumerate(options, 1):
            findings = []
            better = cl72.dominated_by(o, options)
            if better:
                findings.append(("dominated", f"option {options.index(better) + 1} ({describe(better)}) arrives "
                                              f"{mins(better['arrive_at'])} min with {len(rides(better))} rides, "
                                              f"{better['walk_m']} m walk, ${better['fare']['total']:.2f}"))
            r = len(rides(o))
            if not other_mode(o):
                fewer = [k for k in found if k < r and ride_count(found[k][1]) == k
                         and midnight + found[k][0] <= o["arrive_at"] + EXTRA_CHANGE_TOLERANCE_S]
                if fewer:
                    k = min(fewer)
                    findings.append(("extra change", f"{k} rides get there in {ref_min[k]} min: "
                                                     f"{ref_describe(found[k][1])}, walking {ref_walk_minutes(found[k][1]):.1f} min",
                                     outside(found[k][1], *lists)))
            if o["walk_m"] > LONG_WALK_M:
                findings.append(("long walk", f"{o['walk_m']} m"))
            if backtracks(o):
                findings.append(("back-tracking", "rides pass the same stations twice"))
            for finding, detail, *where in findings or [("ok", "")]:
                rows.append(dict(base, option=i, finding=finding, minutes=mins(o["arrive_at"]), rides=r,
                                 walk_min=round(cl72.walk_minutes(o), 1), walk_m=o["walk_m"], fare=o["fare"]["total"],
                                 modes="+".join(sorted(modes(o))), route=describe(o), outside=where[0] if where else "",
                                 detail=detail))
        if not options:
            rows.append(dict(base, option="-", finding="no trip shown" + (" (search finds one)" if found else " (nor the search)"),
                             minutes=min(ref_min.values(), default=""), rides="", walk_min="", walk_m="", fare="",
                             modes="", route=ref_describe(found[min(found)][1]) if found else "",
                             outside=outside(found[min(found)][1], *lists) if found else "", detail=""))
        if n % 25 == 0:
            print(f"{n} journeys, {time.monotonic() - began:.0f} s", file=sys.stderr)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    return rows


def summary(rows):
    for cohort in ("audit", "holdout"):
        mine = [r for r in rows if r["cohort"] == cohort]
        shown = {(r["pair"], r["when"], r["start"], r["goal"], r["option"]) for r in mine if r["option"] != "-"}
        journeys = {(r["pair"], r["when"], r["start"], r["goal"]) for r in mine}
        counts = defaultdict(set)
        for r in mine:
            counts[r["finding"] + (f" (outside the planner's shortlist: {r['outside']})" if r["outside"] else "")].add(
                (r["pair"], r["when"], r["start"], r["goal"], r["option"]))
        print(f"{cohort}: {len(journeys)} journeys, {len(shown)} options shown; "
              + ", ".join(f"{k} {len(v)}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    summary(main(sys.argv[1] if len(sys.argv) > 1 else "multimodal.csv"))
