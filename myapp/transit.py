"""Subway lines as riders see them: the stops in order, how long each hop takes, the real
track shape, and a trip planner that finds the quickest way between two stations.

All of it comes from data/transit.json, built from the MTA's GTFS feed by
`python manage.py build_transit_data`. Every line's stops are stored in the
northbound ("N") order; a train going the other way ("S") visits them backwards.
"""
import heapq
import json
from functools import lru_cache
from pathlib import Path

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .map_data import distance_km
from .stations import catalog

TRANSIT_PATH = Path(__file__).with_name("data") / "transit.json"
EXITS_PATH = Path(__file__).with_name("data") / "exits.json"
MAX_EXITS = 16  # a big station can have dozens; the list stays readable
EXIT_ORDER = {"elevator": 0, "escalator": 1, "ramp": 2, "building": 3, "stairs": 4, "passage": 5}

# How you change trains (shown on the transfer step):
SAME_PLATFORM = "same_platform"  # same station, same direction: wait here or just across
OTHER_PLATFORM = "other_platform"  # same station, the other way: stairs to the other side
WALK_INSIDE = "inside"  # a passage to another part of the same complex
WALK_OUTSIDE = "outside"  # leave, walk on the street, tap in again

NORTH, SOUTH = "N", "S"
FARE_DOLLARS = 3.00  # one subway ride, with free transfers inside the system
TRANSFER_MIN = 4.0  # changing trains: walk to the other platform + wait
CHANGE_PENALTY_MIN = 5.0  # riders would rather stay on one train: each change counts as this much slower
MIN_HOP_MIN = 0.5  # no hop between stations is quicker than this
WALK_KM_PER_MIN = 0.08  # about 4.8 km/h
WALK_DETOUR = 1.25  # streets and corridors aren't straight lines
MIN_WALK_MIN = 1.0
WALK_LINK_KM = 0.2  # stations this close are one complex you can walk through
SAME_NAME_LINK_KM = 0.45  # ...or a bit further if they share a name (Times Sq-42 St, say)
START_RADIUS_KM = 5.0  # from "my location", consider stations this close (the nearest ones, walking)
START_CHOICES = 8
PREFER_PENALTY_MIN = 8.0  # "prefer the 3": every other line counts as this much slower
ALT_PENALTY_MIN = 10.0  # to find a different option, lines already offered count as slower
MAX_OPTIONS = 3
MAX_OPTION_RATIO = 1.6  # don't offer an option much slower than the best one
SAME_TRIP_SLACK_MIN = 4.0  # another line that does the same ride about as fast gets an "or"
SAME_TRIP_SLACK_SHARE = 0.3  # ...or within 30% on a long ride


@lru_cache(maxsize=1)
def load_transit():
    if not TRANSIT_PATH.exists():
        return {"lines": {}}
    return json.loads(TRANSIT_PATH.read_text())


LIRR_PREFIX = "LIRR-"  # LIRR branches are "LIRR-1" ... (see build_transit_data)
LIRR_LINK_KM = 0.35  # an LIRR station and a subway station this close count as one place to change


def is_lirr(route):
    return route.startswith(LIRR_PREFIX)


@lru_cache(maxsize=1)
def lines():
    """{route: [pattern, ...]} for subway lines and LIRR branches; a pattern is {"stops", "mins", "shape", "at"}."""
    data = load_transit()
    return {**data["lines"], **data.get("lirr", {}).get("lines", {})}


@lru_cache(maxsize=1)
def load_exits():
    if not EXITS_PATH.exists():
        return {"exits": {}, "complexes": {}}
    return json.loads(EXITS_PATH.read_text())


def exits_for(station_id, step_free=False):
    """The station's exits, elevators first (only elevators and ramps when step_free, if it has any)."""
    data = load_exits()
    complex_id = data["complexes"].get(station_id)
    # A complex (Times Sq-42 St is four station ids) shares its exits.
    ids = [station_id] + [sid for sid in _siblings(station_id) if sid != station_id]
    if complex_id:
        ids += [sid for sid, c in data["complexes"].items() if c == complex_id and sid not in ids]
    found, seen = [], set()
    for sid in ids:
        for e in data["exits"].get(sid, []):
            key = (e["kind"], round(e["lat"], 4), round(e["lon"], 4))
            if key not in seen:
                seen.add(key)
                found.append(e)
    found.sort(key=lambda e: EXIT_ORDER.get(e["kind"], 9))
    if step_free:
        level = [e for e in found if e["kind"] in ("elevator", "ramp")]
        found = level or found
    return found[:MAX_EXITS]


def same_complex(a, b):
    """True if stations a and b are joined inside the system (one complex)."""
    complexes = load_exits()["complexes"]
    if a in complexes and b in complexes:
        return complexes[a] == complexes[b]
    sa, sb = _stations().get(a, {}), _stations().get(b, {})
    return bool(sa) and sa.get("name") == sb.get("name")


def lirr_stations():
    return load_transit().get("lirr", {}).get("stations", {})


def lirr_names():
    return load_transit().get("lirr", {}).get("names", {})


@lru_cache(maxsize=1)
def _stations():
    return {**{s["id"]: s for s in catalog()["stations"]}, **lirr_stations()}


def station(station_id):
    """A subway or LIRR station by id, or None."""
    return _stations().get(station_id)


def direction_between(route, a, b):
    """N if a train on `route` going from station a reaches b going forward, S if backward, else None."""
    for pattern in lines().get(route, []):
        found = _ordered(pattern, a, b)
        if found:
            return found
    return None


def station_name(station_id):
    station = _stations().get(station_id)
    return station["name"] if station else station_id


def walk_minutes(km):
    return max(MIN_WALK_MIN, round(km * WALK_DETOUR / WALK_KM_PER_MIN, 1))


def headsign(pattern, direction):
    """Where a train on this pattern is headed: its last stop going N, first going S."""
    return station_name(pattern["stops"][-1 if direction == NORTH else 0])


def _ordered(pattern, a, b):
    """The direction a train on `pattern` would take from a to b, or None if it doesn't serve both."""
    stops = pattern["stops"]
    if a not in stops or b not in stops:
        return None
    i, j = stops.index(a), stops.index(b)
    if i == j:
        return None
    return NORTH if i < j else SOUTH


def line_stops(route):
    """The line's main stretch plus its branches, for the "all stops" list.

    The longest pattern is the main line; every other pattern adds the stops it has
    that the main line doesn't, as a branch named after where it ends.
    """
    patterns = lines().get(route)
    if not patterns:
        return None
    main = max(patterns, key=lambda p: len(p["stops"]))
    seen = set(main["stops"])
    branches = []
    for pattern in patterns:
        extra = [sid for sid in pattern["stops"] if sid not in seen]
        if not extra:
            continue
        seen.update(extra)
        # Name the branch after its far end (the end that isn't on the main line).
        end = extra[0] if pattern["stops"][0] not in main["stops"] else extra[-1]
        joins = next((sid for sid in pattern["stops"] if sid in main["stops"]), None)
        branches.append({"toward": station_name(end), "joins": joins, "stops": _stop_list(extra)})
    return {
        "route": route,
        "north": headsign(main, NORTH),
        "south": headsign(main, SOUTH),
        "stops": _stop_list(main["stops"]),
        "branches": branches,
    }


def _stop_list(ids):
    stations = _stations()
    return [{"id": sid, "name": stations[sid]["name"], "lines": stations[sid]["lines"]} for sid in ids if sid in stations]


@lru_cache(maxsize=1)
def lirr_with_transfers():
    """LIRR stations, each with the subway lines you can change to nearby (for the map and search)."""
    subway = [s for s in catalog()["stations"] if "lat" in s]
    found = []
    for st in lirr_stations().values():
        near = sorted({r for s in subway if distance_km((st["lat"], st["lon"]), (s["lat"], s["lon"])) <= LIRR_LINK_KM for r in s["lines"]})
        found.append({**st, "borough": "LIRR", "accessibility": "ADA accessible" if st.get("accessible") else "Accessibility not reported",
                      "subway": near, "kind": "lirr"})
    return found


# ---------- trip planner ----------


@lru_cache(maxsize=1)
def _graph():
    """Ride hops {(route, dir, a): [(b, minutes)]} and walk links {a: [(b, minutes)]}."""
    hops = {}
    for route, patterns in lines().items():
        for pattern in patterns:
            stops, mins = pattern["stops"], pattern["mins"]
            for i in range(len(stops) - 1):
                a, b = stops[i], stops[i + 1]
                minutes = max(MIN_HOP_MIN, round(mins[i + 1] - mins[i], 1))
                for key, to in (((route, NORTH, a), b), ((route, SOUTH, b), a)):
                    current = dict(hops.get(key, []))
                    if to not in current or minutes < current[to]:
                        current[to] = minutes
                    hops[key] = list(current.items())
    served = {}
    for route, direction, station in hops:
        served.setdefault(station, set()).add((route, direction))
    located = [s for s in _stations().values() if "lat" in s and s["id"] in served]
    lirr = set(lirr_stations())
    walks = {}
    for i, a in enumerate(located):
        for b in located[i + 1:]:
            km = distance_km((a["lat"], a["lon"]), (b["lat"], b["lon"]))
            mixed = (a["id"] in lirr) != (b["id"] in lirr)  # LIRR <-> subway (Penn Station, Jamaica...)
            if km <= WALK_LINK_KM or (km <= SAME_NAME_LINK_KM and a["name"] == b["name"]) or (mixed and km <= LIRR_LINK_KM):
                minutes = walk_minutes(km)
                walks.setdefault(a["id"], []).append((b["id"], minutes))
                walks.setdefault(b["id"], []).append((a["id"], minutes))
    return hops, {k: sorted(v) for k, v in served.items()}, walks


def is_step_free(station_id):
    st = _stations().get(station_id, {})
    return st.get("accessibility") == "ADA accessible" or bool(st.get("accessible"))


def _search(starts, goals, extra_board_cost, step_free=False, allowed=None):
    """Dijkstra. Nodes: ("at", station, fresh) on foot, ("ride", station, route, dir) on a train.

    `fresh` means no train yet: the first boarding is free, later ones cost a transfer.
    `starts` is [(station, walk minutes from the start point or 0)].
    Returns the list of (node, minutes for the step into it), or None.
    """
    hops, served, walks = _graph()
    queue, best, parent = [], {}, {}
    for station, minutes in starts:
        node = ("at", station, True)
        if minutes < best.get(node, (float("inf"),))[0]:
            best[node] = (minutes, minutes)
            parent[node] = (None, minutes)
            heapq.heappush(queue, (minutes, minutes, node))
    targets = {("at", goal, False) for goal in goals}
    target = None
    while queue:
        cost, real, node = heapq.heappop(queue)
        if best.get(node, (float("inf"),))[0] < cost:
            continue
        if node in targets:
            target = node
            break
        steps = []
        if node[0] == "at":
            _, station, fresh = node
            for route, direction in served.get(station, []):
                if allowed and not allowed(route):
                    continue
                wait = 0.0 if fresh else TRANSFER_MIN
                penalty = 0.0 if fresh else CHANGE_PENALTY_MIN
                steps.append((("ride", station, route, direction), wait, wait + penalty + extra_board_cost(route)))
            for other, minutes in walks.get(station, []):
                steps.append((("at", other, fresh), minutes, minutes))
        else:
            _, station, route, direction = node
            # Step-free trips only get off (or change) where there are elevators, or at the end.
            if not step_free or station in goals or is_step_free(station):
                steps.append((("at", station, False), 0.0, 0.0))
            for other, minutes in hops.get((route, direction, station), []):
                steps.append((("ride", other, route, direction), minutes, minutes))
        for nxt, minutes, weight in steps:
            new_cost = cost + weight
            if new_cost < best.get(nxt, (float("inf"),))[0]:
                best[nxt] = (new_cost, real + minutes)
                parent[nxt] = (node, minutes)
                heapq.heappush(queue, (new_cost, real + minutes, nxt))
    if target is None:
        return None
    path, node = [], target
    while node is not None:
        previous, minutes = parent[node]
        path.append((node, minutes))
        node = previous
    return list(reversed(path))


def _ride_leg(route, direction, visited):
    """visited: [(station, minutes since boarding)] along one ride."""
    board, exit_ = visited[0][0], visited[-1][0]
    patterns = [p for p in lines()[route] if _ordered(p, board, exit_) == direction]
    signs = list(dict.fromkeys(headsign(p, direction) for p in patterns))
    shape = []
    if patterns:
        p = patterns[0]
        i, j = p["at"][p["stops"].index(board)], p["at"][p["stops"].index(exit_)]
        shape = p["shape"][min(i, j):max(i, j) + 1]
        if i > j:
            shape = shape[::-1]
    minutes = round(visited[-1][1], 1)
    also = []  # other lines making the same ride ("Board the 2 or 3")
    for other, other_patterns in lines().items():
        if other == route:
            continue
        for p in other_patterns:
            if _ordered(p, board, exit_) == direction:
                i, j = p["stops"].index(board), p["stops"].index(exit_)
                if abs(p["mins"][j] - p["mins"][i]) <= minutes + max(SAME_TRIP_SLACK_MIN, minutes * SAME_TRIP_SLACK_SHARE):
                    also.append(other)
                    break
    return {
        "kind": "ride",
        "route": route,
        "also": also,
        "direction": direction,
        "toward": signs,
        "from": {"id": board, "name": station_name(board)},
        "to": {"id": exit_, "name": station_name(exit_)},
        "stops": [{"id": sid, "name": station_name(sid), "min": round(m, 1)} for sid, m in visited],
        "minutes": minutes,
        "shape": shape,
    }


def _legs(path, start_label):
    legs = []
    ride = None  # (route, direction, [(station, minutes)])
    previous_station = None
    for node, minutes in path:
        if node[0] == "ride":
            _, station, route, direction = node
            if ride and ride[0] == route and ride[1] == direction:
                ride[2].append((station, ride[2][-1][1] + minutes))
            else:
                ride = (route, direction, [(station, 0.0)])
                if legs and legs[-1]["kind"] == "transfer":
                    legs[-1]["minutes"] = round(legs[-1]["minutes"] + minutes, 1)
                elif legs and minutes:
                    previous = legs[-1]
                    how = SAME_PLATFORM if previous.get("direction") == direction else OTHER_PLATFORM
                    legs.append({"kind": "transfer", "at": {"id": station, "name": station_name(station)}, "minutes": round(minutes, 1), "how": how})
            continue
        _, station, _fresh = node
        if ride:
            legs.append(_ride_leg(*ride))
            ride = None
        elif previous_station is None and minutes:
            legs.append({"kind": "walk", "from": start_label, "to": _place(station), "minutes": round(minutes, 1)})
        elif previous_station is not None and station != previous_station:
            legs.append({"kind": "walk", "from": {"id": previous_station, "name": station_name(previous_station)},
                         "to": {"id": station, "name": station_name(station)}, "minutes": round(minutes, 1)})
        previous_station = station
    # A walk between two rides is part of the transfer: say whether it stays inside the station.
    for i, leg in enumerate(legs):
        if leg["kind"] == "walk" and i > 0 and leg["from"]["id"]:
            leg["transfer"] = i < len(legs) - 1
            leg["how"] = WALK_INSIDE if same_complex(leg["from"]["id"], leg["to"]["id"]) else WALK_OUTSIDE
    return legs


def _siblings(station_id):
    """The station plus same-named ones next to it: Times Sq-42 St is four ids, one place."""
    stations = _stations()
    me = stations[station_id]
    if "lat" not in me:
        return [station_id]
    return [station_id] + [
        sid for sid, s in stations.items()
        if sid != station_id and s["name"] == me["name"] and "lat" in s
        and distance_km((me["lat"], me["lon"]), (s["lat"], s["lon"])) <= SAME_NAME_LINK_KM
    ]


def _place(station_id):
    """{id, name, lat, lon} for a station: enough to point a walking map at it."""
    station = _stations()[station_id]
    return {"id": station_id, "name": station["name"], "lat": station.get("lat"), "lon": station.get("lon")}


SUBWAY, LIRR = "subway", "lirr"
DEFAULT_MODES = frozenset({SUBWAY})


def plan_trip(goal, start=None, location=None, prefer=None, step_free=False, modes=DEFAULT_MODES):
    """`modes` picks what to ride: {"subway"}, {"lirr"} or both. Trips to or from an LIRR
    station always allow the LIRR, since there's no other way to get there."""
    """Up to MAX_OPTIONS ways to reach station `goal` from station `start` or a (lat, lon)."""
    stations = _stations()
    if goal not in stations or (start is not None and start not in stations):
        return None
    if start is not None:
        starts = [(sid, 0.0) for sid in _siblings(start)]
        start_label = {"id": start, "name": stations[start]["name"]}
    else:
        nearby = sorted(
            ((distance_km(location, (s["lat"], s["lon"])), s["id"]) for s in stations.values()
             if "lat" in s and (not step_free or is_step_free(s["id"]))),
        )[:START_CHOICES]
        starts = [(sid, walk_minutes(km)) for km, sid in nearby if km <= START_RADIUS_KM]
        start_label = {"id": None, "name": None, "lat": location[0], "lon": location[1]}
        if not starts:
            return {"options": []}
    if start == goal:
        return {"options": []}
    lirr_ends = goal in lirr_stations() or (start is not None and start in lirr_stations())
    modes = set(modes) | ({LIRR} if lirr_ends else set())
    if not modes:
        modes = set(DEFAULT_MODES)

    def allowed(route):
        return (LIRR in modes) if is_lirr(route) else (SUBWAY in modes)

    avoided = {}
    options, seen = [], set()
    for _ in range(MAX_OPTIONS + 2):  # a couple of extra tries in case one repeats
        def board_cost(route):
            return avoided.get(route, 0.0) + (PREFER_PENALTY_MIN if prefer and route != prefer else 0.0)
        path = _search(starts, set(_siblings(goal)), board_cost, step_free, allowed)
        if path is None:
            break
        legs = _legs(path, start_label)
        rides = tuple(leg["route"] for leg in legs if leg["kind"] == "ride")
        for route in rides:
            avoided[route] = avoided.get(route, 0.0) + ALT_PENALTY_MIN
        # "2 then 1" and "3 then 1" are one option when the 2 and 3 make the same ride.
        same = tuple(frozenset([leg["route"], *leg["also"]]) for leg in legs if leg["kind"] == "ride")
        if same in seen:
            continue
        seen.add(same)
        minutes = round(sum(leg["minutes"] for leg in legs))
        if options and minutes > options[0]["minutes"] * MAX_OPTION_RATIO:
            break
        options.append({
            "exits": exits_for(legs[-1]["to"]["id"], step_free),  # where you come up at the end
            "minutes": minutes,
            "lirr": any(is_lirr(route) for route in rides),
            "transfers": max(0, len(rides) - 1),
            "routes": list(rides),
            "legs": legs,
        })
        if len(options) == MAX_OPTIONS:
            break
    if prefer:  # the preferred line's option first, even if a little slower
        options.sort(key=lambda o: (prefer not in o["routes"], _effort(o)))
    else:
        options.sort(key=_effort)
    result = {"options": options}
    if step_free:
        ends = [goal] + ([start] if start else [])
        result["not_step_free"] = [stations[sid]["name"] for sid in ends if not is_step_free(sid)]
    return result


def _effort(option):
    """How good an option feels: its minutes, plus a bit for every change of train."""
    return option["minutes"] + CHANGE_PENALTY_MIN * option["transfers"]


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@require_GET
def trip_api(request):
    """GET /api/trip/?to=ID&from=ID (or &lat=&lon=) [&prefer=3] -> ways to get there."""
    goal = request.GET.get("to", "")
    start = request.GET.get("from") or None
    lat, lon = _float(request.GET.get("lat")), _float(request.GET.get("lon"))
    prefer = request.GET.get("prefer") or None
    step_free = request.GET.get("step_free") in ("1", "true")
    modes = {m for m in request.GET.get("modes", SUBWAY).split(",") if m in (SUBWAY, LIRR)} or set(DEFAULT_MODES)
    if not goal or (start is None and (lat is None or lon is None)):
        return JsonResponse({"error": "Give 'to' and either 'from' or 'lat' and 'lon'."}, status=400)
    result = plan_trip(goal, start=start, location=(lat, lon) if start is None else None, prefer=prefer, step_free=step_free, modes=modes)
    if result is None:
        return JsonResponse({"error": "Unknown station."}, status=404)
    stations = _stations()
    result["to"] = {"id": goal, "name": stations[goal]["name"]}
    result["from"] = {"id": start, "name": stations[start]["name"]} if start else None
    result["fare"] = FARE_DOLLARS
    return JsonResponse(result)


@require_GET
def exits_api(request, station_id):
    """GET /api/exits/<id>/ -> the station's exits and the street corners they come out on."""
    if station(station_id) is None:
        return JsonResponse({"error": "Unknown station."}, status=404)
    response = JsonResponse({"station": station_id, "exits": exits_for(station_id)})
    response["Cache-Control"] = "public, max-age=86400"
    return response


@require_GET
def line_api(request, route):
    """GET /api/line/<route>/ -> every stop in order, with branches."""
    data = line_stops(route.upper())
    if data is None:
        return JsonResponse({"error": "Unknown line."}, status=404)
    response = JsonResponse(data)
    response["Cache-Control"] = "public, max-age=3600"
    return response
