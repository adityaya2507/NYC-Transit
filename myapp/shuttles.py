"""Replacement shuttle buses for planned suspensions (CL-38, CL-28 stage 2).

When the MTA suspends part of a line for planned work, its alert usually says that free shuttle buses
run instead ("Free shuttle buses provide alternate service between 125 St and 191 St"). CL-28 already
keeps trips off the closed stations. This module adds the shuttle buses to the trip planner's network, so a
trip can ride the train to the last open station, take the shuttle bus across the closed stretch and carry
on by train, instead of going far around it.

The MTA publishes no shuttle timetable: the alert text only says the buses run. A shuttle here is the line's
own stopping pattern across the closed stretch, from the last open station before it to the first open one
after it (or the end of the line), with a bus every SHUTTLE_HEADWAY_SECONDS and each stretch between two
stations taking SHUTTLE_RIDE_FACTOR times the train's scheduled time plus SHUTTLE_STOP_SECONDS. Every shuttle
leg is marked `estimated`, and the trip card says the times are estimates.
"""
import re

from . import router
from . import transit as tr

SHUTTLE_MODE = "shuttle"
# The alert offers shuttle buses: "shuttle bus", "shuttle buses" (never the S shuttle trains, "shuttle train").
SHUTTLE_TEXT = re.compile(r"\bshuttle\s+bus", re.IGNORECASE)
SHUTTLE_HEADWAY_SECONDS = 10 * 60  # a bus about every 10 minutes (no published timetable)
SHUTTLE_RIDE_FACTOR = 2.0  # a bus in street traffic takes about twice the train's time between stations
SHUTTLE_STOP_SECONDS = 30  # and stops at every station on the way
SHUTTLE_SERVICE_SECONDS = 30 * 3600  # buses all through the service day, like the closure itself (CL-28)
# Shuttle routes use their own direction, so changing between a train and a shuttle at one station is never
# counted as a cross-platform change of trains: you leave the station for the bus stop.
SHUTTLE_DIRECTION_SUFFIX = "-shuttle"
DIRECTIONS = ("N", "S")
SHUTTLE_STOP = "shuttle_stop"  # a change from a train to the shuttle bus: out to the stop outside the station
FROM_SHUTTLE = "from_shuttle"  # and off the shuttle bus, back into a station for a train
# The typical-times planner (no timetable yet, CL-38b) has no departures: boarding a shuttle costs half a headway.
TYPICAL_WAIT_MIN = SHUTTLE_HEADWAY_SECONDS / 2 / 60


def offers_shuttle(alert):
    """Does this suspension's alert say shuttle buses run? Read from the header and the description."""
    return bool(SHUTTLE_TEXT.search(f"{alert.header or ''} {alert.description or ''}"))


def is_shuttle(route):
    return getattr(route, "mode", None) == SHUTTLE_MODE


def real_direction(direction):
    return direction[:-len(SHUTTLE_DIRECTION_SUFFIX)] if direction.endswith(SHUTTLE_DIRECTION_SUFFIX) else direction


def _pattern_for(table, route, direction, closed):
    """The line's pattern in this direction that passes the most closed stations (then the longest)."""
    best, best_key = None, None
    for p in table.patterns:
        if p["route"] != route or p["dir"] != direction:
            continue
        hits = sum(1 for sid in p["stops"] if sid in closed)
        key = (hits, len(p["stops"]))
        if hits and (best_key is None or key > best_key):
            best, best_key = p, key
    return best


def closed_runs(stops, closed):
    """[(first, last)] positions of each unbroken run of closed stations along `stops`: two separate
    suspensions on one line are two shuttles, never one bus across the open stations between them."""
    runs = []
    for i, sid in enumerate(stops):
        if sid not in closed:
            continue
        if runs and runs[-1][1] == i - 1:
            runs[-1][1] = i
        else:
            runs.append([i, i])
    return [tuple(run) for run in runs]


def shuttle_routes(table, shuttles):
    """router.Route objects for each line's shuttle buses, both directions.

    `shuttles`: {route: station ids closed on that line whose alert offers shuttle buses}."""
    out = []
    for route, closed in sorted((shuttles or {}).items()):
        closed = frozenset(closed or ())
        if not closed:
            continue
        for direction in DIRECTIONS:
            p = _pattern_for(table, route, direction, closed)
            if p is None:
                continue
            for first, last in closed_runs(p["stops"], closed):
                lo, hi = max(first - 1, 0), min(last + 1, len(p["stops"]) - 1)
                if hi <= lo:
                    continue
                stops = p["stops"][lo:hi + 1]
                offsets = [0]
                for x in range(lo + 1, hi + 1):
                    train = max(0, p["offsets"][x] - p["offsets"][x - 1])
                    offsets.append(offsets[-1] + round(train * SHUTTLE_RIDE_FACTOR) + SHUTTLE_STOP_SECONDS)
                out.append(router.Route(route, direction + SHUTTLE_DIRECTION_SUFFIX, stops, offsets,
                                        list(range(0, SHUTTLE_SERVICE_SECONDS, SHUTTLE_HEADWAY_SECONDS)),
                                        tr.station_name(stops[-1]), mode=SHUTTLE_MODE))
    return out


def is_shuttle_direction(direction):
    return str(direction).endswith(SHUTTLE_DIRECTION_SUFFIX)


def typical_network(shuttles):
    """For the typical-times planner (transit._search): shuttle hops {(route, dir, a): [(b, minutes)]} and
    {station: [(route, dir)]} from the line's typical stopping patterns, like shuttle_routes does from the timetable."""
    hops, served = {}, {}
    for route, closed in sorted((shuttles or {}).items()):
        closed = frozenset(closed or ())
        patterns = [p for p in tr.lines().get(route, []) if any(sid in closed for sid in p["stops"])]
        if not closed or not patterns:
            continue
        p = max(patterns, key=lambda q: (sum(1 for sid in q["stops"] if sid in closed), len(q["stops"])))
        pairs = set()
        for first, last in closed_runs(p["stops"], closed):  # each closed stretch its own shuttle
            pairs.update(range(max(first - 1, 0), min(last + 1, len(p["stops"]) - 1)))
        for i in sorted(pairs):
            a, b = p["stops"][i], p["stops"][i + 1]
            train = max(tr.MIN_HOP_MIN, p["mins"][i + 1] - p["mins"][i])
            minutes = round(train * SHUTTLE_RIDE_FACTOR + SHUTTLE_STOP_SECONDS / 60, 1)
            # lines() patterns run northward (transit._graph): stops[i] -> stops[i + 1] is north
            for direction, x, y in ((tr.NORTH, a, b), (tr.SOUTH, b, a)):
                key = (route, direction + SHUTTLE_DIRECTION_SUFFIX, x)
                hops.setdefault(key, []).append((y, minutes))
                served.setdefault(x, set()).add(key[:2])
    return hops, {sid: sorted(v) for sid, v in served.items()}


def typical_leg(route, direction, visited):
    """A shuttle ride leg for the typical-times planner (visited: [(station, minutes since boarding)])."""
    leg = tr._ride_leg(route, real_direction(direction), visited)
    leg.pop("service", None)
    leg.update({"mode": SHUTTLE_MODE, "also": [], "estimated": True, "replaces": route,
                "every_min": SHUTTLE_HEADWAY_SECONDS // 60})
    return leg


def ride_leg(r, i, k):
    """A shuttle bus ride in the same shape as a subway ride leg, marked as a free shuttle with estimated times."""
    visited = [(sid, (r.offsets[x] - r.offsets[i]) / 60) for x, sid in enumerate(r.stops[i:k + 1], start=i)]
    leg = tr._ride_leg(r.route, real_direction(r.direction), visited)
    leg.pop("service", None)  # express or local is about trains
    leg.update({"mode": SHUTTLE_MODE, "also": [], "estimated": True, "replaces": r.route,
                "every_min": SHUTTLE_HEADWAY_SECONDS // 60})
    return leg
