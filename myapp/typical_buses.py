"""Buses for the typical-times planner (CL-55, BUG-69).

`transit.plan_trip` answers before the subway timetable has loaded (the first minute or two after
every Render wake) and when the timed search finds nothing. It had no buses, so a place far from the
subway (Bellerose, 84-42 250th St) was given a 98-minute walk to Jamaica-179 St instead of the Q43.
The bus schedule is bundled with the app (buses.py, `bus.json.gz`), so it is there at once.

When a trip's end is more than FAR_WALK_MIN from the subway, `network` adds the bus routes that stop
near that end and run around the time of travel, in the shape `transit._search` takes:

- hops {(route, direction, node): [(next node, minutes)]} from the pattern's own running times,
- served {node: [(route, direction)]} where the bus picks up,
- walks {node: [(other, minutes, "bus")]} between a bus stop and the subway stations (and other
  bus stops) close to it,
- waits {direction: minutes}: half the usual gap between buses of that route around then,
- starts [(node, walk minutes)] and goals {node: walk minutes} at the far end(s).

`direction` is "<GTFS direction><DIRECTION_MARK><pattern index>", so it never matches a subway
direction ("N"/"S") and the ride leg knows which pattern it rode. Nothing here changes buses.py.
"""
import statistics

from . import airtrain
from . import buses as bus
from . import landmass
from . import transit as tr

FAR_WALK_MIN = 10.0  # an end this far from the subway gets buses (planner.FAR_WALK_SECONDS, in minutes)
DIRECTION_MARK = "-bus:"
NEAR_END_METRES = bus.NEAR_END_METRES  # bus stops this close to the far end are worth a look
NEAR_END_STOPS = bus.NEAR_END_STOPS
TO_SUBWAY_METRES = bus.TO_SUBWAY_METRES  # a bus stop this close to a subway station is a change
BUS_TO_BUS_METRES = bus.BUS_TO_BUS_METRES
MAX_PATTERNS_PER_END = 40  # local bus patterns kept per far end
# Express buses (BM, BxM, QM, SIM, X) cost $7.25, not $3.00. The timed planner lets one lead only when it saves
# a lot of time (planner.EXPRESS_*); these typical times are too rough for that call, so only local buses here.
WINDOW_AFTER_SECONDS = 3600  # buses leaving within this hour of the time of travel set the usual gap
MIN_WAIT_MIN = 2.0  # half the gap, but at least this (a bus every 2 minutes still isn't at the stop)
MAX_WAIT_MIN = 20.0  # and at most this (one bus an hour: count the half-hour you'd plan around it)
SINGLE_BUS_GAP_SECONDS = WINDOW_AFTER_SECONDS  # one bus in the window: assume about one an hour
MIN_HOP_MIN = tr.MIN_HOP_MIN
SECONDS_PER_MIN = 60
METRES_PER_KM = 1000
BUS_LOAD_WAIT_SECONDS = 25  # a far end waits this long for the bus schedule's first load (planner's too)


def is_bus_direction(direction):
    return DIRECTION_MARK in str(direction)


def _pattern_index(direction):
    return int(str(direction).split(DIRECTION_MARK, 1)[1])


def _walk(metres):
    return tr.walk_minutes(metres / METRES_PER_KM)


def place(node):
    """{id: None, name, lat, lon, bus_stop} for a bus stop node, like planner._place."""
    schedule = bus.current()
    if schedule is None:
        return {"id": None, "name": ""}
    return schedule.place(node[len(bus.NODE_PREFIX):])


def is_far(points):
    """points [(station, walk minutes)]: is the nearest subway station further than FAR_WALK_MIN?"""
    return not points or min(m for _, m in points) > FAR_WALK_MIN


def _usual_gap(starts, lo, hi):
    """Median seconds between buses starting in [lo, hi], or None when none starts then."""
    times = sorted(s for s in starts if lo <= s <= hi)
    if not times:
        return None
    if len(times) == 1:
        return SINGLE_BUS_GAP_SECONDS
    return statistics.median(b - a for a, b in zip(times, times[1:]))


def network(far_points, day, at_seconds, schedule=None, stations_near=None):
    """Bus routes near the far end(s) of one trip, or None (no bus schedule, nothing running).

    far_points: [(lat, lon)] ends far from the subway. day, at_seconds: the service day and
    seconds into it (timetable.service_day) of the time of travel. A pattern is used only when one
    of its buses passes around then: never a bus that doesn't run at that hour."""
    if not far_points:
        return None
    schedule = schedule or bus.current(wait_seconds=BUS_LOAD_WAIT_SECONDS)
    if schedule is None:
        return None
    if stations_near is None:
        from .planner import _stations_near as stations_near
    # only stops on the same land as the end, as in the timed planner (A2-19): never a bus across the water;
    # and at the JFK terminals, only a stop along that terminal's frontage (CL-70, airtrain.walkable_stops)
    stop_at = lambda f: schedule.stops[f[1]][1:3]
    near_by_end = [airtrain.walkable_stops(p, landmass.nearest_shore(p, schedule.near(p, NEAR_END_METRES), stop_at),
                                           stop_at)[:NEAR_END_STOPS]
                   for p in far_points]

    def gap(pi):
        p = schedule.patterns[pi]
        run = p.offsets[-1] if len(p.offsets) else 0
        # a bus that set off up to a whole run ago may still reach the stop
        return _usual_gap(schedule.starts(pi, day), at_seconds - run, at_seconds + WINDOW_AFTER_SECONDS)

    chosen = []  # pattern indexes, nearest stops first, each end its own share
    for near in near_by_end:
        count = 0
        for _, sid in near:
            for pi in schedule.at_stop.get(sid, ()):
                if count >= MAX_PATTERNS_PER_END or pi in chosen or bus.is_express(schedule.patterns[pi].route) \
                        or gap(pi) is None:
                    continue
                chosen.append(pi)
                count += 1
    if not chosen:
        return None
    # One route's buses are split into patterns by time band; the wait counts all of them.
    by_route = {}
    for pi in chosen:
        p = schedule.patterns[pi]
        by_route.setdefault((p.route, p.dir), []).append(pi)
    hops, served, waits, used = {}, {}, {}, set()
    for (route, gtfs_dir), members in by_route.items():
        starts = sorted(s for pi in members for s in schedule.starts(pi, day))
        lo = at_seconds - max(schedule.patterns[pi].offsets[-1] for pi in members)
        usual = _usual_gap(starts, lo, at_seconds + WINDOW_AFTER_SECONDS) or SINGLE_BUS_GAP_SECONDS
        wait = round(min(MAX_WAIT_MIN, max(MIN_WAIT_MIN, usual / 2 / SECONDS_PER_MIN)), 1)
        # the same stops in a different time band: keep the one with most buses around now
        best = {}
        for pi in members:
            p = schedule.patterns[pi]
            key = tuple(p.stops)
            score = len([s for s in schedule.starts(pi, day) if lo <= s <= at_seconds + WINDOW_AFTER_SECONDS])
            if key not in best or score > best[key][0]:
                best[key] = (score, pi)
        for _, pi in best.values():
            p = schedule.patterns[pi]
            direction = f"{gtfs_dir}{DIRECTION_MARK}{pi}"
            waits[direction] = wait
            nodes = [bus.node(x) for x in p.stops]
            used.update(nodes)
            for i in range(len(nodes) - 1):
                minutes = max(MIN_HOP_MIN, round((p.offsets[i + 1] - p.offsets[i]) / SECONDS_PER_MIN, 1))
                hops.setdefault((route, direction, nodes[i]), []).append((nodes[i + 1], minutes))
                if i not in p.no_pickup:
                    served.setdefault(nodes[i], set()).add((route, direction))
    walks = {}
    for n in used:
        _, lat, lon = schedule.stops[n[len(bus.NODE_PREFIX):]]
        for station, metres in stations_near((lat, lon), TO_SUBWAY_METRES):
            minutes = _walk(metres)
            walks.setdefault(n, []).append((station, minutes, "bus"))
            walks.setdefault(station, []).append((n, minutes, "bus"))
        for metres, other in schedule.near((lat, lon), BUS_TO_BUS_METRES):
            o = bus.node(other)
            if o != n and o in used:
                walks.setdefault(n, []).append((o, _walk(metres), "bus"))
    ends = [[(bus.node(sid), _walk(metres)) for metres, sid in near] for near in near_by_end]
    # outside the bundled schedule's dates, bus times come from a stand-in week (Buses.reference_day):
    # the planner then marks the bus legs, as planner.plan_timed does (CL-02)
    outdated = not schedule.reference_day(day)[1]
    return {"hops": hops, "served": {k: sorted(v) for k, v in served.items()}, "walks": walks,
            "waits": waits, "ends": ends, "no_dropoff": _no_dropoff(schedule, by_route), "outdated": outdated}


def _no_dropoff(schedule, by_route):
    """{(direction, node)} where the bus doesn't let riders off (GTFS drop_off_type 1)."""
    out = set()
    for (_, gtfs_dir), members in by_route.items():
        for pi in members:
            p = schedule.patterns[pi]
            for i in p.no_dropoff:
                out.add((f"{gtfs_dir}{DIRECTION_MARK}{pi}", bus.node(p.stops[i])))
    return out


def typical_leg(route, direction, visited, wait=None):
    """A bus ride leg for the typical-times planner, in the shape of planner._bus_ride_leg.
    visited: [(bus stop node, minutes since boarding)]."""
    schedule = bus.current()
    pattern = schedule.patterns[_pattern_index(direction)] if schedule else None
    stops = []
    for node, minutes in visited:
        where = place(node)
        stops.append({"id": None, "name": where["name"], "lat": where.get("lat"), "lon": where.get("lon"),
                      "min": round(minutes, 1)})
    info = (schedule.routes.get(route) if schedule else None) or {}
    heading = ""
    if pattern is not None:
        board = visited[0][0][len(bus.NODE_PREFIX):]
        sids = list(pattern.stops)
        if board in sids:
            heading = schedule.side(pattern, sids.index(board))
    sign = pattern.headsign if pattern is not None else ""
    leg = {
        "kind": "ride", "mode": "bus", "route": route, "also": [],
        "direction": pattern.dir if pattern is not None else "",
        "toward": [bus._title(sign) if sign.isupper() or " via " in sign else sign],
        "from": place(visited[0][0]), "to": place(visited[-1][0]),
        "stops": stops, "minutes": round(visited[-1][1], 1),
        "shape": [[s["lat"], s["lon"]] for s in stops], "color": info.get("color") or bus.BUS_BLUE,
        "route_name": info.get("name", ""), "heading": heading, "estimated": True,
    }
    if wait is not None:
        leg["every_min"] = round(wait * 2)  # the usual gap between buses around the time of travel
    return leg
