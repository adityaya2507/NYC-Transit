"""Subway lines as riders see them: the stops in order, how long each hop takes, the real
track shape, and a trip planner that finds the quickest way between two stations.

All of it comes from data/transit.json, built from the MTA's GTFS feed by
`python manage.py build_transit_data`. Every line's stops are stored in the
northbound ("N") order; a train going the other way ("S") visits them backwards.
"""
import heapq
import json
from dataclasses import dataclass, field
from typing import Callable
from functools import lru_cache
from pathlib import Path

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from . import landmass
from .map_data import distance_km
from .stations import catalog
from .fares import trip_fare

TRANSIT_PATH = Path(__file__).with_name("data") / "transit.json"
EXITS_PATH = Path(__file__).with_name("data") / "exits.json"
COMPLEXES_PATH = Path(__file__).with_name("data") / "complexes.json"  # the MTA's own list of joined stations
TRANSFERS_PATH = Path(__file__).with_name("data") / "transfers.json"  # built by build_transfers
ELEVATORS_PATH = Path(__file__).with_name("data") / "elevators.json"  # built by build_elevators
PASSAGES_PATH = Path(__file__).with_name("data") / "passages.json"  # free passages the MTA's files don't list yet (CL-62)
SECONDS_PER_DAY = 24 * 3600
MAX_EXITS = 16  # a big station can have dozens; the list stays readable
EXIT_ORDER = {"elevator": 0, "escalator": 1, "ramp": 2, "building": 3, "stairs": 4, "passage": 5}
STEP_FREE_ENTRANCE_KINDS = ("elevator", "ramp")  # the only entrances a step-free trip may use
# An exit this far from its own station belongs to another one (BUG-59: Herald Sq listed Union Sq's stairs,
# Union St a Greenpoint Av elevator). The farthest real exit in exits.json is 0.30 km (191 St's Broadway
# building); the nearest misplaced one is 0.87 km.
MISPLACED_EXIT_KM = 0.5

# How you change trains (shown on the transfer step):
SAME_PLATFORM = "same_platform"  # same station, same direction: wait here or just across
OTHER_PLATFORM = "other_platform"  # same station, the other way: stairs to the other side
WALK_INSIDE = "inside"  # a passage to another part of the same complex
WALK_OUTSIDE = "outside"  # leave, walk on the street, tap in again

NORTH, SOUTH = "N", "S"
INF = float("inf")
FARE_DOLLARS = 3.00  # one subway ride, with free transfers inside the system
SUBWAY_CHANGE_SECONDS = 180  # the MTA's usual time to change trains in a station
CROSS_PLATFORM_SECONDS = 60  # step off one train and onto the other
OTHER_CHANGE_SECONDS = 120  # bus stops, the ferry and the LIRR: the MTA's list has only the subway
STEP_FREE_CHANGE_SECONDS = 120  # waiting for elevators, on top, for every change that isn't across the platform
TRANSFER_MIN = 4.0  # changing trains: walk to the other platform + wait
CHANGE_PENALTY_MIN = 5.0  # riders would rather stay on one train: each change counts as this much slower
MIN_HOP_MIN = 0.5  # no hop between stations is quicker than this
WALK_KM_PER_MIN = 0.08  # about 4.8 km/h
WALK_DETOUR = 1.25  # streets and corridors aren't straight lines
MIN_WALK_MIN = 1.0
WALK_LINK_KM = 0.2  # stations this close are one complex you can walk through
SAME_NAME_LINK_KM = 0.45  # ...or a bit further if they share a name (Times Sq-42 St, say)
STREET_WALK_KM = 0.6  # any two stations this close: you can walk between them on the street
OUT_OF_SYSTEM_PENALTY_MIN = 10.0  # walking out to another station mid-trip means paying again
START_RADIUS_KM = 2.0  # from a place, walk at most this far to a station (about 30 min)
START_CHOICES = 8
FAR_RADIUS_KM = 8.0  # with nothing within START_RADIUS_KM, still walk to a station up to this far
FAR_CHOICES = 3
PREFER_PENALTY_MIN = 8.0  # "prefer the 3": every other line counts as this much slower
ALT_PENALTY_MIN = 10.0  # to find a different option, lines already offered count as slower
MAX_OPTION_RATIO = 1.6  # don't offer an option much slower than the best one
MAX_OPTION_SLACK_MIN = 8  # ...but on a short trip, a few minutes slower is fine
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


MNR_PREFIX = "MNR-"  # Metro-North lines are "MNR-1" (Hudson) ... (see mnr.py, built from the MTA's GTFS)


def is_mnr(route):
    return route.startswith(MNR_PREFIX)


def is_rail(route):
    """A commuter railroad line (LIRR or Metro-North): its own ticket, offered like the LIRR."""
    return is_lirr(route) or is_mnr(route)


def _mnr_network():
    from . import mnr  # here: mnr imports the timetable module, which must not load before transit's data

    return mnr.network()


@lru_cache(maxsize=1)
def lines():
    """{route: [pattern, ...]} for subway lines and LIRR branches; a pattern is {"stops", "mins", "shape", "at"}."""
    data = load_transit()
    return {**data["lines"], **data.get("lirr", {}).get("lines", {}), **_mnr_network().get("lines", {})}


@lru_cache(maxsize=1)
def load_exits():
    if not EXITS_PATH.exists():
        return {"exits": {}, "complexes": {}}
    data = json.loads(EXITS_PATH.read_text())
    data["exits"] = without_misplaced(data["exits"], {s["id"]: s for s in catalog()["stations"]})
    # The complex ids in the entrance data have mistakes (it put Herald Sq in Union Sq's complex) and gaps,
    # so use the MTA's station list: a station it doesn't join to another is a complex of its own (BUG-47).
    joined = json.loads(COMPLEXES_PATH.read_text())["complexes"]
    data["complexes"] = {s["id"]: joined.get(s["id"], s["id"]) for s in catalog()["stations"]}
    return data


def misplaced_exits(exits, stations):
    """[(station id, exit, km)]: exits farther than MISPLACED_EXIT_KM from their own station. `exits` is
    exits.json's {station id: [exit]}, `stations` {station id: station}; a station without coordinates keeps all."""
    found = []
    for sid, listed in exits.items():
        station = stations.get(sid) or {}
        if "lat" not in station:
            continue
        for e in listed:
            km = distance_km((station["lat"], station["lon"]), (e["lat"], e["lon"]))
            if km > MISPLACED_EXIT_KM:
                found.append((sid, e, km))
    return found


def without_misplaced(exits, stations):
    """`exits` without the misplaced ones (misplaced_exits), so no trip is sent to another station's exit."""
    drop = {(sid, id(e)) for sid, e, _ in misplaced_exits(exits, stations)}
    return {sid: [e for e in listed if (sid, id(e)) not in drop] for sid, listed in exits.items()}


@lru_cache(maxsize=1)
def load_elevators():
    """{equipment number: {"stations", "lines", "street" (only if it starts at the street)}}."""
    if not ELEVATORS_PATH.exists():
        return {}
    return json.loads(ELEVATORS_PATH.read_text())["elevators"]


def street_elevators(station_id):
    """Where the accessible elevators from the street to this station's own lines are, in the MTA's words:
    ["14 St and 4th Av (NE corner)"]. "" means there is one but the MTA doesn't say where. Elevators of
    another station in the complex count only if the MTA says they serve these lines too."""
    lines = set(_stations().get(station_id, {}).get("lines", []))
    found = []
    for e in load_elevators().values():
        if "street" in e and station_id in e["stations"] and (not e["lines"] or lines & set(e["lines"])) and e["street"] not in found:
            found.append(e["street"])
    return found


def _all_exits(station_id):
    """Every street entrance/exit of a station's complex (deduplicated), unsorted, untrimmed."""
    data = load_exits()
    complex_id = data["complexes"].get(station_id)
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
    return found


def nearest_entrance(station_id, point, step_free=False, entering=True):
    """(entrance, km): the street entrance of a station closest to a point (straight line).
    Step-free trips only use elevators and ramps. If we know of none at the station, the entrance is
    None (never stairs: the rider is told to look for the accessible entrance) and the distance is
    to the nearest entrance we know. Falls back to (None, km to the station's centre) when we have
    no entrance data."""
    exits = [e for e in _all_exits(station_id) if not entering or e.get("entry", True)]
    if step_free:
        level = [e for e in exits if e["kind"] in STEP_FREE_ENTRANCE_KINDS]
        if not level and exits:
            nearest = min(distance_km(point, (e["lat"], e["lon"])) for e in exits)
            return None, nearest
        exits = level
    if exits:
        best = min(exits, key=lambda e: distance_km(point, (e["lat"], e["lon"])))
        return best, distance_km(point, (best["lat"], best["lon"]))
    st = _stations().get(station_id) or {}
    return None, distance_km(point, (st["lat"], st["lon"])) if "lat" in st else START_RADIUS_KM * 2


def entrance_info(exit_):
    """What a walk leg says about the entrance or exit to use."""
    if not exit_:
        return None
    return {k: exit_.get(k) for k in ("kind", "corner", "streets", "lat", "lon")}


def exits_for(station_id, step_free=False):
    """The station's exits, elevators first (only elevators and ramps when step_free: none if we know
    of none, rather than stairs)."""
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
        found = [e for e in found if e["kind"] in STEP_FREE_ENTRANCE_KINDS]
    return found[:MAX_EXITS]


@lru_cache(maxsize=1)
def _transfers():
    if not TRANSFERS_PATH.exists():
        return {"same": {}, "between": {}}
    return json.loads(TRANSFERS_PATH.read_text())


@lru_cache(maxsize=1)
def _subway_ids():
    return frozenset(s["id"] for s in catalog()["stations"])


# Stations where one id covers two levels (BUG-92). The MTA's station list joins two GTFS stops under one id,
# each on its own level: W 4 St-Wash Sq `167` is A32 (8 Av: A, C, E, upper level) and D20 (6 Av: B, D, F, M,
# lower); 145 St `151` is A12 (8 Av: A, C, upper) and D13 (Concourse: B, D, lower). Each level has two island
# platforms with cross-platform changes between its own local and express trains, so going the same way is
# "same platform" only within one level. Source: stations.json `gtfs_stop_ids`, and the station layouts on
# Wikipedia ("The A and C are on the upper level and the B and D are on the lower level"; W 4 St: "Both levels
# use identical platform arrangements ... cross-platform interchanges between local and express trains in each
# direction"). Queensboro Plaza (718 + R09) is left alone: the 7 and N/W do share platforms there.
PLATFORM_LEVELS = {
    "167": (frozenset("ACE"), frozenset("BDFM")),
    "151": (frozenset("AC"), frozenset("BD")),
}


def _line(route):
    route = str(route or "")
    return route[:-1] if len(route) > 1 and route.endswith("X") else route  # the FX, 6X and 7X stop where the F, 6, 7 do


def same_level(station_id, route_a, route_b):
    """True unless the two lines stop on different levels of one station id (BUG-92). A line this table doesn't
    place is treated as another level, so we never promise a change across the platform without evidence."""
    levels = PLATFORM_LEVELS.get(str(station_id))
    if not levels:
        return True
    a, b = _line(route_a), _line(route_b)
    return any(a in level and b in level for level in levels)


def change_seconds(station_id, same_direction=False):
    """How long to allow for changing trains within one station, by the MTA's own numbers. Its 0 means
    the other train is across the platform, which is only true going the same way."""
    listed = _transfers()["same"].get(station_id)
    if listed is None:  # a subway station the MTA doesn't list, or else a bus stop or the LIRR
        return SUBWAY_CHANGE_SECONDS if station_id in _subway_ids() else OTHER_CHANGE_SECONDS
    if listed == 0:
        return CROSS_PLATFORM_SECONDS if same_direction else SUBWAY_CHANGE_SECONDS
    return listed


def passage_minutes(a, b, walked):
    """Minutes to change between two stations: the MTA's time (transfers.txt) or the walk, whichever is longer."""
    listed = _transfers()["between"].get("|".join(sorted((a, b))))
    return walked if listed is None else max(walked, listed / 60)


@dataclass(frozen=True)
class Passage:
    """One way along a free passage inside the fare gates that the MTA's own files don't list (CL-62)."""
    a: str
    b: str
    minutes: float
    opens: int  # seconds after midnight, New York time
    closes: int
    step_free: bool

    def open_at(self, seconds):
        """Open at this many seconds after the service day's midnight (past 24:00 is the next morning)."""
        t = seconds % SECONDS_PER_DAY
        return self.opens <= t < self.closes if self.opens <= self.closes else (t >= self.opens or t < self.closes)


def _clock_seconds(text):
    hours, minutes = text.split(":")
    return int(hours) * 3600 + int(minutes) * 60


@lru_cache(maxsize=1)
def extra_passages():
    """Both ways along each passage in passages.json, from its `from` station to its `to` station and to the
    rest of `to`'s complex (adding the MTA's change time from `to` to that station)."""
    if not PASSAGES_PATH.exists():
        return ()
    complexes = load_exits()["complexes"]
    between = _transfers()["between"]
    out = []
    for p in json.loads(PASSAGES_PATH.read_text())["passages"]:
        a, to = p["from"], p["to"]
        joined = [to] + sorted(sid for sid, c in complexes.items() if to in complexes and c == complexes[to] and sid != to)
        for b in joined:
            minutes = p["minutes"] + (0 if b == to else between.get("|".join(sorted((to, b))), 0) / 60)
            for x, y in ((a, b), (b, a)):
                out.append(Passage(x, y, round(minutes, 1), _clock_seconds(p["opens"]), _clock_seconds(p["closes"]),
                                   bool(p["step_free"])))
    return tuple(out)


def same_complex(a, b):
    """True if stations a and b are joined inside the fare gates (one complex, by the MTA's list). A railroad
    station never is, whatever its name: the G's Broadway and the LIRR's are miles apart."""
    complexes = load_exits()["complexes"]
    return a == b or (a in complexes and complexes.get(a) == complexes.get(b))


def lirr_stations():
    return load_transit().get("lirr", {}).get("stations", {})


def lirr_names():
    return load_transit().get("lirr", {}).get("names", {})


def mnr_stations():
    """Metro-North stations by id ("MN<stop_id>"); empty until data/mnr.json.gz is built."""
    return _mnr_network().get("stations", {})


def mnr_names():
    return _mnr_network().get("names", {})


def rail_stations():
    """LIRR and Metro-North stations: their trips need a railroad ticket and use their own timetables."""
    return {**lirr_stations(), **mnr_stations()}


@lru_cache(maxsize=1)
def _stations():
    return {**{s["id"]: s for s in catalog()["stations"]}, **rail_stations()}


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


# ---------- strip maps (the Stops page) ----------

# When a line stops somewhere, in the MTA's own words for strip maps.
SERVICE_ALL = "all_times"
SERVICE_NO_NIGHTS = "no_late_nights"
SERVICE_NIGHTS = "late_nights"
SERVICE_RUSH = "rush_hours"
SERVICE_WEEKDAYS = "weekdays"
SERVICE_PART = "part_time"
LATE_NIGHT_HOURS = range(0, 6)
RUSH_HOURS = (6, 7, 8, 9, 15, 16, 17, 18, 19)


def complex_transfers(station_id, route=None):
    """Lines you can change to at a station without leaving the system: its own lines, plus
    stations joined to it by an in-station passage (e.g. Times Sq to 42 St-Port Authority).
    Returns ({route, ...}, [names of joined stations with a different name])."""
    stations = _stations()
    me = stations.get(station_id)
    if not me:
        return set(), []
    lines_here = set(me.get("lines", []))
    joined = []
    _, _, walks = _graph()
    for other, _minutes, inside in walks.get(station_id, ()):
        if not inside or other not in stations:
            continue
        lines_here.update(stations[other].get("lines", []))
        if stations[other]["name"] != me["name"] and stations[other]["name"] not in joined:
            joined.append(stations[other]["name"])
    lines_here.discard(route)
    return lines_here, joined


def station_transfers(station_id):
    """Where you can change trains from this station without paying again: the other platforms
    and stations joined to it inside the system, with the lines there, the walk and whether
    that platform is step-free. Nearest first."""
    stations = _stations()
    if station_id not in stations:
        return []
    _, _, walks = _graph()
    found = []
    for other, minutes, inside in walks.get(station_id, ()):
        if not inside or other not in stations:
            continue
        st = stations[other]
        found.append({
            "id": other, "name": st["name"], "lines": st.get("lines", []), "minutes": max(1, round(minutes)),
            "same_name": st["name"] == stations[station_id]["name"], "ada": _ada(other),
        })
    found.sort(key=lambda f: (f["minutes"], f["name"]))
    return found


def _reference_days(table, today=None):
    """A weekday, a Saturday and a Sunday the timetable covers (nearest from today)."""
    from datetime import date, timedelta

    from . import timetable as tt

    today = today or date.today()
    found = {}
    for n in range(0, 21):
        day = today + timedelta(days=n)
        kind = "weekday" if day.weekday() < 5 else "saturday" if day.weekday() == 5 else "sunday"
        if kind not in found and tt._active_services(table.services, day):
            found[kind] = day
        if len(found) == 3:
            break
    return found


def service_times(route, table):
    """{station id: SERVICE_*} for one route from the real timetable: does it stop there at all
    times, all times except late nights, late nights only, rush hours only, weekdays only?"""
    from . import timetable as tt

    days = _reference_days(table)
    if not days:
        return {}
    # station -> {"weekday": set(hours), "saturday": ..., "sunday": ...}
    hours = {}
    for kind, day in days.items():
        active = tt._active_services(table.services, day)
        for p in table.patterns:
            if p["route"] != route:
                continue
            starts = [s for sid in active for s in p["trips"].get(sid, ())]
            if not starts:
                continue
            for i, sid in enumerate(p["stops"]):
                bucket = hours.setdefault(sid, {}).setdefault(kind, set())
                for start in starts:
                    bucket.add(((start + p["offsets"][i]) % tt.DAY_SECONDS) // 3600)
    result = {}
    for sid, by_day in hours.items():
        weekday = by_day.get("weekday", set())
        weekend = by_day.get("saturday", set()) | by_day.get("sunday", set())
        every = weekday | weekend
        nights = any(h in LATE_NIGHT_HOURS for h in every)
        days_ = any(h not in LATE_NIGHT_HOURS for h in every)
        if nights and days_ and weekend:
            result[sid] = SERVICE_ALL
        elif days_ and not nights and weekend:
            result[sid] = SERVICE_NO_NIGHTS
        elif nights and not days_:
            result[sid] = SERVICE_NIGHTS
        elif weekday and not weekend and weekday <= set(RUSH_HOURS) | set(LATE_NIGHT_HOURS):
            result[sid] = SERVICE_RUSH
        elif weekday and not weekend:
            result[sid] = SERVICE_WEEKDAYS
        else:
            result[sid] = SERVICE_PART
    return result


def _ada(sid):
    note = (_stations().get(sid) or {}).get("accessibility", "")
    if note == "ADA accessible" or (_stations().get(sid) or {}).get("accessible"):
        return "full"
    if "partial" in note.lower():
        return "partial"
    return "none"


@lru_cache(maxsize=64)
def _strip_map(route, built):
    """line_stops() plus what a strip map shows at every stop (cached per timetable build)."""
    from . import timetable as tt

    data = line_stops(route)
    if data is None:
        return None
    table = tt._state["table"] if built else None
    times = service_times(route, table) if table is not None else {}
    ends = set()
    for pattern in lines().get(route, []):
        if pattern["stops"]:
            ends.update((pattern["stops"][0], pattern["stops"][-1]))

    def enrich(stop):
        transfers, joined = complex_transfers(stop["id"], route)
        station = _stations().get(stop["id"]) or {}
        return {**stop, "transfers": sorted(transfers, key=_line_sort_key), "joined": joined, "ada": _ada(stop["id"]),
                "outage_names": station.get("outage_names", [station.get("name", "")]),
                "service": times.get(stop["id"], SERVICE_ALL if not times else SERVICE_PART), "terminal": stop["id"] in ends}

    return {
        **data,
        "stops": [enrich(s) for s in data["stops"]],
        "branches": [{**b, "stops": [enrich(s) for s in b["stops"]]} for b in data["branches"]],
        "service_known": bool(times),
    }


def _line_sort_key(route):
    order = "1234567ACEBDFMGJZLNQRWS"
    return (order.index(route[0]) if route[0] in order else 99, route)


def strip_map(route):
    from . import timetable as tt

    table = tt._state["table"]
    return _strip_map(route, table.built if table is not None else None)


def _rail_with_transfers(rail, kind, label):
    subway = [s for s in catalog()["stations"] if "lat" in s]
    found = []
    for st in rail.values():
        near = sorted({r for s in subway if distance_km((st["lat"], st["lon"]), (s["lat"], s["lon"])) <= LIRR_LINK_KM for r in s["lines"]})
        found.append({**st, "borough": label, "accessibility": "ADA accessible" if st.get("accessible") else "Accessibility not reported",
                      "subway": near, "kind": kind})
    return found


@lru_cache(maxsize=1)
def lirr_with_transfers():
    """LIRR stations, each with the subway lines you can change to nearby (for the map and search)."""
    return _rail_with_transfers(lirr_stations(), "lirr", "LIRR")


@lru_cache(maxsize=1)
def mnr_with_transfers():
    """Metro-North stations, each with the subway lines you can change to nearby (empty until the data is built)."""
    return _rail_with_transfers(mnr_stations(), "mnr", "Metro-North")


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
    lirr = set(rail_stations())  # railroad stations (LIRR and Metro-North) link to the subway further away
    walks = {}
    for i, a in enumerate(located):
        for b in located[i + 1:]:
            km = distance_km((a["lat"], a["lon"]), (b["lat"], b["lon"]))
            mixed = (a["id"] in lirr) != (b["id"] in lirr)  # railroad <-> subway (Penn Station, Jamaica, Grand Central...)
            linked = km <= WALK_LINK_KM or (km <= SAME_NAME_LINK_KM and a["name"] == b["name"]) or (mixed and km <= LIRR_LINK_KM)
            joined = same_complex(a["id"], b["id"])  # the MTA's list, even when far apart (51 St - Lexington Av/53 St)
            if linked or joined or km <= STREET_WALK_KM:
                minutes = walk_minutes(km)
                # "inside": a passage within one complex (free). Otherwise it's a walk on the street.
                inside = joined
                # The MTA's minimum time counts on the street too: its free out-of-system transfers
                # (Lexington Av/63 St to 59 St) are listed with 5 minutes, more than the walk alone (BUG-70).
                minutes = passage_minutes(a["id"], b["id"], minutes)
                walks.setdefault(a["id"], []).append((b["id"], minutes, inside))
                walks.setdefault(b["id"], []).append((a["id"], minutes, inside))
    return hops, {k: sorted(v) for k, v in served.items()}, walks


def is_step_free(station_id):
    st = _stations().get(station_id, {})
    return st.get("accessibility") == "ADA accessible" or bool(st.get("accessible"))


@dataclass(frozen=True)
class Weights:
    """How one search values things. Every strategy (fastest, fewest transfers...) is a Weights."""
    change_penalty: float = CHANGE_PENALTY_MIN  # extra "minutes" per change of train
    walk_factor: float = 1.0  # walking minutes count this many times
    board_extra: Callable[[str], float] = field(default=lambda route: 0.0)  # per line (prefer, disruptions)
    allowed: Callable[[str], bool] = field(default=lambda route: True)  # lines you may ride


END = ("end",)


def _search(starts, goals, weights, step_free=False, blocked=frozenset(), closed_stops=None, shuttle_net=None,
            bus_net=None, ferry_net=None):
    """Dijkstra over (station, line, direction) states.

    Nodes: ("at", station, fresh) on foot, ("board", station, route, dir) just boarded, ("ride", station, route, dir)
    on a train after at least one stop, and END.
    `fresh` means no train yet: the first boarding is free, later ones cost a transfer.
    `starts` is [(station, walk minutes from the start)]; `goals` is {station: walk minutes to the end}.
    Edge weights are minutes adjusted by `weights`; the real minutes are tracked alongside.
    `closed_stops` {route: station ids} (planned suspensions, CL-28/CL-33): no boarding, getting off or riding
    through those stations on that line. `shuttle_net` (shuttles.typical_network, CL-38b): replacement shuttle
    buses as extra hops and boardings, in their own direction ("N-shuttle"); closed stations don't apply to them.
    `bus_net` (typical_buses.network, CL-55): bus routes near a far end, as hops, boardings, walks between bus
    stops and stations, and a usual wait per direction; every bus stop is step-free (buses kneel).
    `ferry_net` (typical_ferry.network, CL-57): the Staten Island Ferry as hops and boardings, with the usual wait for a boat.
    Returns [(node, real minutes for the step into it), ...] or None.
    """
    from .buses import is_node as is_bus_stop
    from .shuttles import TYPICAL_WAIT_MIN, is_shuttle_direction

    hops, served, walks = _graph()
    shuttle_hops, shuttle_served = shuttle_net or ({}, {})
    bus_net = bus_net or {}
    bus_hops, bus_served, bus_walks = bus_net.get("hops", {}), bus_net.get("served", {}), bus_net.get("walks", {})
    bus_waits, no_dropoff = bus_net.get("waits", {}), bus_net.get("no_dropoff", frozenset())
    ferry_net = ferry_net or {}
    ferry_hops, ferry_served, ferry_waits = ferry_net.get("hops", {}), ferry_net.get("served", {}), ferry_net.get("waits", {})
    closed_stops = closed_stops or {}
    shut = lambda route, sid, direction="": sid in closed_stops.get(route, ()) and not is_shuttle_direction(direction)
    queue, best, parent = [], {}, {}
    start_ids = {station for station, _ in starts}
    # Step-free: you can only board, change or walk to platforms with elevators (or your own start/end).
    usable = lambda sid: is_bus_stop(sid) or (is_step_free(sid) and sid not in blocked)
    reachable = (lambda sid: sid in start_ids or sid in goals or usable(sid)) if step_free else (lambda sid: True)
    def hop_from(node, cost):  # on to the next stop (a "ride" node: off allowed there)
        _, station, route, direction = node
        key = (route, direction, station)
        for other, minutes in hops.get(key) or shuttle_hops.get(key) or bus_hops.get(key) or ferry_hops.get(key, []):
            nxt = ("ride", other, route, direction)
            if not shut(route, other, direction) and cost + minutes < best.get(nxt, INF):
                best[nxt], parent[nxt] = cost + minutes, (node, minutes)
                heapq.heappush(queue, (cost + minutes, nxt))

    for station, minutes in starts:
        node = ("at", station, True)
        cost = minutes * weights.walk_factor
        if cost < best.get(node, INF):
            best[node] = cost
            parent[node] = (None, minutes)
            heapq.heappush(queue, (cost, node))
    while queue:
        cost, node = heapq.heappop(queue)
        if best.get(node, INF) < cost:
            continue
        if node == END:
            break
        steps = []
        if node[0] == "at":
            _, station, fresh = node
            if not fresh and station in goals:
                steps.append((END, goals[station], goals[station] * weights.walk_factor))
            boardings = (served.get(station, []) + shuttle_served.get(station, []) + bus_served.get(station, [])
                         + ferry_served.get(station, [])) if reachable(station) else []
            for route, direction in boardings:
                if not weights.allowed(route) or shut(route, station, direction):
                    continue
                if direction in bus_waits:  # the usual wait for that bus, first boarding or not (CL-55)
                    wait = bus_waits[direction]
                elif direction in ferry_waits:  # the usual wait for a boat, first boarding or not (CL-57)
                    wait = ferry_waits[direction]
                else:
                    wait = (0.0 if fresh else TRANSFER_MIN) + (TYPICAL_WAIT_MIN if is_shuttle_direction(direction) else 0.0)
                penalty = 0.0 if fresh else weights.change_penalty
                # "board": on the train but not moved yet, so getting off here isn't a ride (BUG-84). Its only
                # way on is to the next stop, so it's expanded here rather than queued (it'd cost ~35% more).
                board, board_cost = ("board", station, route, direction), cost + wait + penalty + weights.board_extra(route)
                if board_cost < best.get(board, INF):
                    best[board], parent[board] = board_cost, (node, wait)
                    hop_from(board, board_cost)
            for other, minutes, inside in walks.get(station, []) + bus_walks.get(station, []):
                if not reachable(other):
                    continue
                # (a walk between a bus stop and the subway is "bus": OMNY's bus-subway transfer is free)
                # Leaving the system mid-trip means paying again, so it has to be worth it.
                toll = 0.0 if fresh or inside else OUT_OF_SYSTEM_PENALTY_MIN
                steps.append((("at", other, fresh), minutes, minutes * weights.walk_factor + toll))
        else:
            _, station, route, direction = node
            # Step-free trips only get off (or change) where there are elevators, or at the end.
            if (not step_free or station in goals or usable(station)) and (direction, station) not in no_dropoff:
                steps.append((("at", station, False), 0.0, 0.0))
            hop_from(node, cost)
        for nxt, minutes, weight in steps:
            new_cost = cost + weight
            if new_cost < best.get(nxt, INF):
                best[nxt] = new_cost
                parent[nxt] = (node, minutes)
                heapq.heappush(queue, (new_cost, nxt))
    if END not in parent:
        return None
    path, node = [], END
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
        "service": service_type(route, direction, [sid for sid, _ in visited]),
        "direction": direction,
        "toward": signs,
        "from": {"id": board, "name": station_name(board)},
        "to": {"id": exit_, "name": station_name(exit_)},
        "stops": [{"id": sid, "name": station_name(sid), "min": round(m, 1)} for sid, m in visited],
        "minutes": minutes,
        "shape": shape,
    }


def service_type(route, direction, stops):
    """Express or local, from the published stopping patterns (never guessed from the line's name).

    `stops`: the stations this ride actually stops at, in order. It's "express" when another subway
    pattern serves both ends in the same direction and stops at every one of our stations plus some
    we skip; "local" when some other pattern serving both ends skips stations we stop at. Otherwise
    (nothing else runs between the two, or the patterns don't nest) None: nothing is claimed.
    """
    if is_rail(route) or len(stops) < 2:
        return None
    board, exit_ = stops[0], stops[-1]
    ours = set(stops)
    skipped, local_lines, faster = set(), set(), False
    for other, patterns in lines().items():
        if is_rail(other):
            continue
        for p in patterns:
            if board not in p["stops"] or exit_ not in p["stops"] or _ordered(p, board, exit_) != direction:
                continue
            i, j = sorted((p["stops"].index(board), p["stops"].index(exit_)))
            theirs = set(p["stops"][i:j + 1])
            if ours < theirs:
                skipped |= theirs - ours
                if other != route:
                    local_lines.add(other)
            elif theirs < ours:
                faster = True
    if skipped:
        return {"type": "express", "skips": len(skipped), "local": sorted(local_lines, key=_line_sort_key)}
    if faster:
        return {"type": "local"}
    return None


def _legs(path, start_label, end_label=None, step_free=False, bus_waits=None, ferry_waits=None):
    from . import shuttles, typical_buses, typical_ferry
    from .buses import is_node as is_bus_stop

    def ride_leg(route, direction, visited):
        if typical_ferry.is_ferry_direction(direction):  # the Staten Island Ferry (CL-57)
            return typical_ferry.typical_leg(direction, _place, (ferry_waits or {}).get(direction))
        if typical_buses.is_bus_direction(direction):
            return typical_buses.typical_leg(route, direction, visited, (bus_waits or {}).get(direction))
        return (shuttles.typical_leg if shuttles.is_shuttle_direction(direction) else _ride_leg)(route, direction, visited)

    def where(sid):  # a station, or a bus stop (CL-55)
        return typical_buses.place(sid) if is_bus_stop(sid) else _place(sid)

    def named(sid):
        return typical_buses.place(sid) if is_bus_stop(sid) else {"id": sid, "name": station_name(sid)}

    def bus_walk(a, b, minutes):
        """A street walk to or from a bus stop, shaped like planner._legs' (exit and entrance on the station side)."""
        walk = {"kind": "walk", "from": where(a), "to": where(b), "minutes": round(minutes, 1), "to_bus": is_bus_stop(b)}
        if not is_bus_stop(a):
            walk["exit"] = door(a, walk["to"], entering=False, step_free=step_free)
        if not is_bus_stop(b):
            walk["entrance"] = door(b, walk["from"], step_free=step_free)
        if is_bus_stop(a) and is_bus_stop(b):
            walk["between_stops"] = True
        return walk

    legs = []
    ride = None  # (route, direction, [(station, minutes)])
    previous_station = None
    for node, minutes in path:
        if node == END:
            if minutes and end_label:  # walk from the last station to an address or place
                walk = {"kind": "walk", "from": where(previous_station), "to": end_label, "minutes": round(minutes, 1), "final": True}
                if not is_bus_stop(previous_station):
                    walk["exit"] = door(previous_station, end_label, entering=False, step_free=step_free)
                legs.append(walk)
            continue
        if node[0] in ("board", "ride"):
            _, station, route, direction = node
            if node[0] == "ride" and ride and ride[0] == route and ride[1] == direction:
                ride[2].append((station, ride[2][-1][1] + minutes))
            else:
                ride = (route, direction, [(station, 0.0)])
                if legs and legs[-1]["kind"] == "transfer":
                    legs[-1]["minutes"] = round(legs[-1]["minutes"] + minutes, 1)
                elif minutes and (legs or typical_buses.is_bus_direction(direction)
                                  or typical_ferry.is_ferry_direction(direction)):  # a bus's or boat's wait counts from the start too
                    previous = legs[-1] if legs else {}
                    how = ("bus_stop" if typical_buses.is_bus_direction(direction)
                           else FERRY_LANDING if typical_ferry.is_ferry_direction(direction)  # wait at the terminal (Codex, #163)
                           else shuttles.SHUTTLE_STOP if shuttles.is_shuttle_direction(direction)
                           else shuttles.FROM_SHUTTLE if previous.get("mode") == shuttles.SHUTTLE_MODE
                           else SAME_PLATFORM if previous.get("direction") == direction
                           and same_level(station, previous.get("route"), route) else OTHER_PLATFORM)
                    legs.append({"kind": "transfer", "at": named(station), "minutes": round(minutes, 1), "how": how})
            continue
        _, station, _fresh = node
        if ride:
            legs.append(ride_leg(*ride))
            ride = None
        elif previous_station is None and minutes and is_bus_stop(station):
            legs.append({"kind": "walk", "from": start_label, "to": where(station), "minutes": round(minutes, 1), "to_bus": True})
        elif previous_station is None and minutes:
            legs.append({"kind": "walk", "from": start_label, "to": _place(station), "minutes": round(minutes, 1),
                         "entrance": door(station, start_label, step_free=step_free)})
        elif previous_station is not None and station != previous_station and (is_bus_stop(station) or is_bus_stop(previous_station)):
            legs.append(bus_walk(previous_station, station, minutes))
        elif previous_station is not None and station != previous_station:
            legs.append({"kind": "walk", "from": {"id": previous_station, "name": station_name(previous_station)},
                         "to": {"id": station, "name": station_name(station)}, "minutes": round(minutes, 1)})
        previous_station = station
    # A walk between two rides is part of the transfer: say whether it stays inside the station.
    for i, leg in enumerate(legs):
        if leg["kind"] == "walk" and i > 0 and leg["from"]["id"] and leg["to"].get("id"):
            leg["transfer"] = i < len(legs) - 1
            leg["how"] = WALK_INSIDE if same_complex(leg["from"]["id"], leg["to"]["id"]) else WALK_OUTSIDE
    return legs


def _siblings(station_id):
    """The station plus the same-named ones joined to it: Times Sq-42 St is four ids, one place. Not the
    other 23 St or 72 St a few blocks away: those are different stations (BUG-42)."""
    stations = _stations()
    me = stations[station_id]
    if "lat" not in me:
        return [station_id]
    return [station_id] + [
        sid for sid, s in stations.items()
        if sid != station_id and s["name"] == me["name"] and "lat" in s and same_complex(station_id, sid)
        and distance_km((me["lat"], me["lon"]), (s["lat"], s["lon"])) <= SAME_NAME_LINK_KM
    ]


def _place(station_id):
    """{id, name, lat, lon} for a station: enough to point a walking map at it."""
    station = _stations()[station_id]
    return {"id": station_id, "name": station["name"], "lat": station.get("lat"), "lon": station.get("lon")}


SUBWAY, LIRR = "subway", "lirr"
FERRY_LANDING = "ferry_landing"  # a change's `how` when the next ride is a boat: "Wait at the … ferry landing"
NYCFERRY = "nycferry"  # NYC Ferry: asked for, or offered when clearly quicker (planner.py)
DEFAULT_MODES = frozenset({SUBWAY})

# Strategies: each finds the best trip by a different measure, so the options really differ.
FASTEST, FEWEST_TRANSFERS, LEAST_WALKING, AVOIDS_DISRUPTIONS = "fastest", "fewest_transfers", "least_walking", "avoids_disruptions"
FEWEST_TRANSFERS_PENALTY_MIN = 30.0  # a change of train "costs" half an hour: avoid changes if at all possible
LEAST_WALKING_FACTOR = 4.0  # a minute on foot counts as four
DISRUPTION_PENALTY_MIN = 15.0  # boarding a line with delays or changes counts as 15 minutes slower
GOOD_STATUSES = {"Good Service", "Good service"}
CLOSED_STATUSES = {"Suspended"}  # never route over a suspended line if there's any other way
MAX_OPTIONS = 4
METERS_PER_KM = 1000


def step_free_ends(ids, blocked=()):
    """For a step-free trip, the platforms of a station you may use: the accessible ones (elevator
    working) if it has any. 14 St-Union Sq is three ids; only two of them have elevators, so a
    wheelchair user who picks "14 St-Union Sq" must not be sent to the 4/5/6 platform.
    A station with no accessible platform at all is kept (the trip then carries a warning)."""
    ids = list(ids)
    good = [sid for sid in ids if is_step_free(sid) and sid not in blocked]
    return good or ids


def _start_points(station_id=None, point=None, step_free=False, skip=(), blocked=()):
    """[(station, walk minutes)] to begin from: the station (and same-named ones), or stations near a point
    (leaving out the station ids in `skip`, e.g. LIRR stations when planning by subway).
    Step-free: only accessible stations, and from a point never one in `blocked` (elevator out)."""
    if station_id is not None:
        siblings = _siblings(station_id)
        return [(sid, 0.0) for sid in (step_free_ends(siblings, blocked) if step_free else siblings)]
    # Shortlist by the station's centre, then measure to the nearest usable entrance: a big
    # station's far entrance can be much closer than its centre (and vice versa).
    # Never a station across water: a straight-line walk from Jersey City to Rector St or from Governors Island to
    # South Ferry isn't a walk (A2-19). With none on the same land, there's no start here, not a swim.
    usable = [s for s in _stations().values()
              if "lat" in s and s["id"] not in skip and (not step_free or (is_step_free(s["id"]) and s["id"] not in blocked))]
    usable = landmass.nearest_shore(point, usable, lambda s: (s["lat"], s["lon"]))
    shortlist = sorted((distance_km(point, (s["lat"], s["lon"])), s["id"]) for s in usable)[:START_CHOICES * 2]
    measured = sorted((nearest_entrance(sid, point, step_free)[1], sid) for _, sid in shortlist)[:START_CHOICES]
    near = [(sid, walk_minutes(km)) for km, sid in measured if km <= START_RADIUS_KM]
    if near:
        return near
    # Places far from the subway (eastern Queens, much of Staten Island): no station within an
    # easy walk. Plan with the closest few anyway, so the answer is a long walk, not "no route".
    return [(sid, walk_minutes(km)) for km, sid in measured[:FAR_CHOICES] if km <= FAR_RADIUS_KM]


def access_points(station_id=None, point=None, step_free=False, skip=(), blocked=()):
    """_start_points, except from or to a point at the JFK terminals (CL-70): there no verified pedestrian path
    reaches the streets, so the subway and the railroads are reached only by the AirTrain at Howard Beach,
    Sutphin Blvd-Archer Av and Jamaica (airtrain.start_points), never by a walk to Laurelton or Locust Manor."""
    if station_id is None and point is not None:
        from . import airtrain
        if airtrain.at_terminals(point):
            usable = (lambda sid: is_step_free(sid) and sid not in blocked) if step_free else None
            return airtrain.start_points(_stations(), skip, usable)
    return _start_points(station_id, point, step_free, skip, blocked)


MAX_WALK_CHOICES = (200, 3000)  # metres a rider may set as "walk at most" (about 3 to 40 minutes)
AVOIDABLE = ("bus", "rail", "ferry")  # kinds of transport a rider can leave out (rail = LIRR)


def max_walk_param(value):
    """A max_walk query value (metres) -> int within MAX_WALK_CHOICES, or None for no limit."""
    try:
        metres = int(float(value))
    except (TypeError, ValueError):
        return None
    if metres <= 0:
        return None
    return max(MAX_WALK_CHOICES[0], min(MAX_WALK_CHOICES[1], metres))


def walk_limit(points, max_walk_m, seconds=False, group=None):
    """[(stop, walk minutes or seconds)] -> those within max_walk_m on foot.

    When none is that close, all are kept (an honest long walk beats "no route"); the options that
    walk further than asked are marked by mark_walk_limit, never hidden. `group(stop)` splits the
    stops into kinds limited separately (LIRR stations must not crowd out the subway, say).
    """
    points = list(points)
    if not max_walk_m or not points:
        return points
    limit = walk_minutes(max_walk_m / METERS_PER_KM) * (60 if seconds else 1)
    kinds = {}
    for p in points:
        kinds.setdefault(group(p[0]) if group else None, []).append(p)
    kept = []
    for members in kinds.values():
        kept += [p for p in members if p[1] <= limit] or members
    return [p for p in points if p in kept]


def mark_walk_limit(result, max_walk_m):
    """Mark options that walk further than the rider's limit and put the ones within it first."""
    if not result or not max_walk_m:
        return result
    result["max_walk_m"] = max_walk_m
    options = result.get("options") or []
    for option in options:
        if option.get("walk_m", 0) > max_walk_m:
            option["over_max_walk"] = True
    options.sort(key=lambda o: bool(o.get("over_max_walk")))  # stable: keeps the planner's order otherwise
    if options and all(o.get("over_max_walk") for o in options):
        result["max_walk_unmet"] = True
    return result


SAME_SPOT_KM = 0.15  # two addresses this close: no ride (a short walk at most)


def same_spot(a, b):
    """True when both trip ends are points (lat, lon) within SAME_SPOT_KM of each other."""
    return bool(a and b) and distance_km(a, b) <= SAME_SPOT_KM


def avoid_param(value):
    """An avoid query value ("bus,rail") -> the set of known kinds in it."""
    return {kind for kind in (value or "").lower().split(",") if kind in AVOIDABLE}


def door(station_id, place, entering=True, step_free=False):
    """The entrance (or exit) of station_id nearest to an address/place label, for walk legs."""
    if not place or place.get("lat") is None:
        return None
    return entrance_info(nearest_entrance(station_id, (place["lat"], place["lon"]), step_free, entering)[0])


def _point_label(point, name):
    return {"id": None, "name": name, "lat": point[0], "lon": point[1]}


def _walked_minutes(leg):
    """Minutes spent actually walking on a walk leg, for its metres (BUG-75). A walk between two stations
    can take longer than the walking: on the street the MTA's minimum change time (CL-48's 5 minutes from
    Lexington Av/63 St to 59 St) and the time for elevators on a step-free trip are waiting, so a street
    walk counts only the walk between the two stations. Inside one complex the stations' points are often
    a few metres apart while the corridors aren't, so there the MTA's time (CL-18) stays the best measure
    of the walk; only the elevator time comes off."""
    minutes = leg["minutes"]
    stations = _stations()
    a, b = (leg.get("from") or {}).get("id"), (leg.get("to") or {}).get("id")
    here, there = stations.get(a), stations.get(b)
    if here and there and "lat" in here and "lat" in there:
        walked = walk_minutes(distance_km((here["lat"], here["lon"]), (there["lat"], there["lon"])))
        if same_complex(a, b):
            walked = passage_minutes(a, b, walked)
        minutes = min(minutes, walked)
    return minutes


def _metrics(legs, problems):
    """Numbers the cards show: minutes, transfers, walking metres, stops, lines with problems."""
    rides = [leg for leg in legs if leg["kind"] == "ride"]
    walk_minutes_total = sum(_walked_minutes(leg) for leg in legs if leg["kind"] == "walk")
    routes = [leg["route"] for leg in rides]
    return {
        "minutes": round(sum(leg["minutes"] for leg in legs)),
        "transfers": max(0, len(rides) - 1),
        "routes": routes,
        "walk_m": round(walk_minutes_total * WALK_KM_PER_MIN * METERS_PER_KM / WALK_DETOUR),
        "stops": sum(len(leg["stops"]) - 1 for leg in rides),
        "disrupted": sorted({r for r in routes if problems.get(r) and problems[r] not in GOOD_STATUSES}),
        "lirr": any(is_lirr(r) for r in routes),
        "mnr": any(is_mnr(r) for r in routes),
        "fare": trip_fare(legs),  # OMNY full fare with the free/step-up transfer rules (fares.py)
    }


def plan_trip(goal=None, start=None, location=None, prefer=None, step_free=False, modes=DEFAULT_MODES,
              goal_point=None, start_name=None, goal_name=None, exclude=(), problems=None, max_walk_m=None,
              blocked=frozenset(), elevators_known=True, suspensions=None, buses=False, when=None, ferry=True):
    """Up to MAX_OPTIONS meaningfully different ways from A to B.

    A is station `start` or point `location`; B is station `goal` or point `goal_point` (lat, lon).
    `problems` is {route: current status} (from the live alerts); `exclude` are lines not to ride.
    Several searches run with different Weights (fastest, fewest transfers, least walking,
    avoiding disrupted lines) plus a couple that avoid lines already used, then each option
    is labelled with what it's best at. `blocked`: stations whose accessible elevator is out
    (step-free trips keep off them, see accessibility.status); `elevators_known`: whether that list
    could be trusted (if not, no option is graded verified step-free). `suspensions` (planned.suspensions_at):
    lines and stations with no trains at the trip's time, kept off unless nothing else gets there, as in
    planner.plan_timed (CL-33). `buses`: when an end is a place far from the subway, also ride the buses near it
    (typical_buses, CL-55), as they run around `when` (a datetime; default now). `ferry`: ride the Staten Island
    Ferry (typical_ferry, CL-57), with the usual wait for a boat around `when`; False for avoid=ferry.
    """
    from . import accessibility

    stations = _stations()
    problems = problems or {}
    if (goal is None and goal_point is None) or (start is None and location is None):
        return None
    if (goal is not None and goal not in stations) or (start is not None and start not in stations):
        return None
    if start is not None and start == goal:
        return {"options": []}
    if same_spot(location if start is None else None, goal_point if goal is None else None):
        return {"options": [], "same_place": True}
    lirr_ends = any(sid in rail_stations() for sid in (start, goal) if sid)
    modes = (set(modes) or set(DEFAULT_MODES)) | ({LIRR} if lirr_ends else set())
    rail = rail_stations()
    subway_only = set(stations) - set(rail)

    def near(station_id, point):
        """Start or end points: the nearest subway stations, plus the nearest railroad stations when
        the railroads may be ridden, picked separately (as planner.plan_timed does). Mixed, a place by
        an LIRR station (Bellerose) got only LIRR stations and no subway trip at all (CL-52, BUG-78).
        As before, a station beyond START_RADIUS_KM is used only when no station of either kind is
        within it: a far railroad station never joins a trip that has the subway close by."""
        if station_id is not None:
            return _start_points(station_id, None, step_free, blocked=blocked)
        kinds = [access_points(None, point, step_free, skip=rail, blocked=blocked)]
        if LIRR in modes:
            kinds.append(access_points(None, point, step_free, skip=subway_only, blocked=blocked))
        easy = walk_minutes(START_RADIUS_KM)
        found = [p for points in kinds for p in points]
        close = [p for p in found if p[1] <= easy]
        return close or found

    starts = near(start, location)
    if goal is not None:
        goals = {sid: 0.0 for sid in (step_free_ends(_siblings(goal), blocked) if step_free else _siblings(goal))}
        end_label = None
    else:
        goals = dict(walk_limit(near(None, goal_point), max_walk_m, group=_is_rail_station))
        end_label = _point_label(goal_point, goal_name)
    bus_net = _typical_bus_net(starts if start is None else None, location, goal_point,
                               list(goals.items()) if goal is None else None, when) if buses else None
    if bus_net:  # CL-55: the bus stops near a far end are starts or goals too
        far_start, far_goal = bus_net["ends"]
        starts = starts + far_start
        goals = {**goals, **{node: minutes for node, minutes in far_goal if node not in goals}}
    starts = walk_limit(starts, max_walk_m, group=_walk_group)
    if bus_net:
        goals = dict(walk_limit(list(goals.items()), max_walk_m, group=_walk_group))
    start_label = {"id": start, "name": stations[start]["name"]} if start else _point_label(location, start_name)
    if not starts or not goals:
        return {"options": []}
    ends = {sid for sid, _ in starts} | set(goals)  # your own start and end are always allowed (with a warning)

    excluded = {r.upper() for r in exclude}
    closed = {r for r, status in problems.items() if status in CLOSED_STATUSES}
    suspensions = suspensions or {}
    closed |= set(suspensions.get("lines") or ())
    segments = {r: frozenset(s) for r, s in (suspensions.get("segments") or {}).items() if s}
    from .shuttles import typical_network

    shuttle_net = typical_network(suspensions.get("shuttles")) if segments else None  # CL-38b
    ferry_net = _typical_ferry_net(when) if ferry and SUBWAY in modes and ferry_ok(excluded) else None  # CL-57
    ferry_waits = (ferry_net or {}).get("waits")

    def allowed_with(skip):
        def allowed(route):
            if route in excluded or route in skip:
                return False
            return (LIRR in modes) if is_rail(route) else (SUBWAY in modes)  # "lirr" = railroads (LIRR and Metro-North)
        return allowed

    def extra(route, avoided=None, disruptions=False):
        cost = (avoided or {}).get(route, 0.0)
        if prefer and route != prefer:
            cost += PREFER_PENALTY_MIN
        if disruptions and problems.get(route) not in (None, *GOOD_STATUSES):
            cost += DISRUPTION_PENALTY_MIN
        return cost

    allowed = allowed_with(closed)
    strategies = [
        (FASTEST, Weights(board_extra=extra, allowed=allowed)),
        (FEWEST_TRANSFERS, Weights(change_penalty=FEWEST_TRANSFERS_PENALTY_MIN, board_extra=extra, allowed=allowed)),
        (LEAST_WALKING, Weights(walk_factor=LEAST_WALKING_FACTOR, board_extra=extra, allowed=allowed)),
    ]
    if any(status not in GOOD_STATUSES for status in problems.values()):
        strategies.append((AVOIDS_DISRUPTIONS, Weights(board_extra=lambda r: extra(r, disruptions=True), allowed=allowed)))
    avoided = {}
    strategies.append((None, Weights(board_extra=lambda r: extra(r, avoided), allowed=allowed)))
    # Alternatives that skip the fastest trip's first line, or its last line (filled in below).
    skip_first, skip_last = set(), set()
    strategies.append((None, Weights(board_extra=extra, allowed=lambda r: allowed(r) and r not in skip_first)))
    strategies.append((None, Weights(board_extra=extra, allowed=lambda r: allowed(r) and r not in skip_last)))

    options, by_key = [], {}
    for name, weights in strategies:
        def search(ends, weights=weights):
            return _search(starts, ends, weights, step_free, blocked, segments, shuttle_net, bus_net, ferry_net)
        path = search(goals)
        if path is None and (closed or segments) and name == FASTEST:  # only a suspended line gets you there
            def search(ends):  # noqa: F811 - the out-and-back check below searches the same way again
                return _search(starts, ends, Weights(board_extra=extra, allowed=allowed_with(set())), step_free, blocked,
                               bus_net=bus_net, ferry_net=ferry_net)
            path = search(goals)
        path = _no_out_and_back(path, goals, search)
        if step_free and path is not None and not accessibility.drop_unsafe([path], blocked, ends, accessibility.path_problems):
            path = None  # last line of defence (see accessibility.drop_unsafe)
        if path is None:
            continue
        legs = _legs(path, start_label, end_label, step_free, (bus_net or {}).get("waits"), ferry_waits)
        rides = [leg for leg in legs if leg["kind"] == "ride"]
        if name == FASTEST and rides:
            for leg in rides:
                avoided[leg["route"]] = avoided.get(leg["route"], 0.0) + ALT_PENALTY_MIN
            skip_first.update([rides[0]["route"], *rides[0]["also"]])
            skip_last.update([rides[-1]["route"], *rides[-1]["also"]])
        # "2 then 1" and "3 then 1" are one option when the 2 and 3 make the same ride.
        key = tuple(frozenset([leg["route"], *leg["also"]]) for leg in rides) or ("walk",)
        if key in by_key:
            continue
        option = {"legs": legs, "labels": [], **_metrics(legs, problems)}
        if bus_net and bus_net.get("outdated") and any(leg.get("mode") == "bus" for leg in rides):
            # bus times from a stand-in week: the same flags as planner.plan_timed (CL-02), shown by trip.js
            option["bus_schedule_outdated"] = True
            for leg in rides:
                if leg.get("mode") == "bus":
                    leg["schedule_outdated"] = True
        last_station = next((leg["to"]["id"] for leg in reversed(legs) if (leg.get("to") or {}).get("id")), None)
        ends_on_bus = bool(rides) and rides[-1].get("mode") == "bus"  # off a bus at the end: no station exits (CL-55)
        option["exits"] = [] if ends_on_bus else exits_for(last_station or "", step_free)
        if options and option["minutes"] > options[0]["minutes"] * MAX_OPTION_RATIO + MAX_OPTION_SLACK_MIN:
            continue
        by_key[key] = option
        options.append(option)
    if not options:
        return {"options": []}

    # Label each option with what it's best at.
    fastest = min(options, key=lambda o: (o["minutes"], o["transfers"]))
    fastest["labels"].append(FASTEST)
    fewest = min(options, key=lambda o: (o["transfers"], o["minutes"]))
    if fewest["transfers"] < fastest["transfers"]:
        fewest["labels"].append(FEWEST_TRANSFERS)
    walking = min(options, key=lambda o: (o["walk_m"], o["minutes"]))
    if walking["walk_m"] < fastest["walk_m"]:
        walking["labels"].append(LEAST_WALKING)
    if fastest["disrupted"]:
        calm = [o for o in options if not o["disrupted"]]
        if calm:
            min(calm, key=lambda o: o["minutes"])["labels"].append(AVOIDS_DISRUPTIONS)

    def order(o):
        return (prefer is not None and prefer not in o["routes"], o is not fastest, not o["labels"], _effort(o))

    options.sort(key=order)
    result = {"options": options[:MAX_OPTIONS]}
    if step_free:  # grade (and label) every option: verified, unverified or not step-free
        result["step_free_status"] = accessibility.grade_options(result["options"], blocked, elevators_known)
        result["not_step_free"] = accessibility.not_step_free(result["options"], [sid for sid in (goal, start) if sid], blocked)
    return result


def _back_where_it_boarded(path):
    """The goal station of a trip whose last ride ends at the station where its first ride began, else None.
    Such a trip rides out and back (BUG-84, Account 3 on #172): it can only win because a trip must ride before
    it ends, when the stop nearest both ends is the same one, and getting off where you boarded isn't a ride."""
    boarded = next((node[1] for node, _ in path if node[0] == "board"), None)
    left = next((node[1] for node, _ in reversed(path) if node[0] == "ride"), None)
    return path[-2][0][1] if boarded is not None and boarded == left and len(path) >= 2 else None


def _no_out_and_back(path, goals, search):
    """`path`, or if it rides out and back, the best trip that doesn't: searched again (with `search(goals)`,
    the same weights and fallback) without the goal station it came back to, until none is left. None when
    there's no other way: then the page offers the walk (map.js shows it when there are no options)."""
    left = dict(goals)
    while path is not None and (back_at := _back_where_it_boarded(path)) is not None:
        left.pop(back_at, None)
        path = search(left) if left else None
    return path


def _walk_group(stop):
    """walk_limit's kinds: railroad stations, bus stops (CL-55) and subway stations are limited apart."""
    from .buses import is_node as is_bus_stop
    return "bus" if is_bus_stop(stop) else _is_rail_station(stop)


def ferry_ok(excluded):
    from .ferry import ROUTE
    return ROUTE not in excluded


def _typical_ferry_net(when):
    """typical_ferry.network around `when` (a datetime; default now), or None. A failure only means no ferry."""
    from datetime import datetime, timezone
    from . import timetable, typical_ferry
    try:
        day, seconds = timetable.service_day(when or datetime.now(timezone.utc))
        return typical_ferry.network(day, seconds)
    except Exception:  # noqa: BLE001 - plan without the ferry rather than fail
        import logging
        logging.getLogger(__name__).exception("typical-times ferry failed; planning without it")
        return None


def _typical_bus_net(starts, location, goal_point, goals, when):
    """typical_buses.network for the ends of a trip that are places far from the subway, with each end's
    bus stops in "ends" ([start stops], [goal stops]), or None. A failure only means no buses."""
    from . import typical_buses
    from . import timetable

    far = []
    if location is not None and starts is not None and typical_buses.is_far(starts):
        far.append(("start", location))
    if goal_point is not None and goals is not None and typical_buses.is_far(goals):
        far.append(("goal", goal_point))
    if not far:
        return None
    from datetime import datetime, timezone
    try:
        day, seconds = timetable.service_day(when or datetime.now(timezone.utc))
        net = typical_buses.network([point for _, point in far], day, seconds)
    except Exception:  # noqa: BLE001 - buses are a bonus here: plan without them rather than fail
        import logging
        logging.getLogger(__name__).exception("typical-times buses failed; planning without them")
        return None
    if net is None:
        return None
    ends = dict(zip((kind for kind, _ in far), net["ends"]))
    net["ends"] = (ends.get("start", []), ends.get("goal", []))
    return net


def _effort(option):
    """How good an option feels: its minutes, plus a bit for every change of train."""
    return option["minutes"] + CHANGE_PENALTY_MIN * option["transfers"]


def _when(value):
    """An epoch-seconds query value -> aware datetime, or None."""
    number = _float(value)
    if number is None:
        return None
    from datetime import datetime, timezone
    return datetime.fromtimestamp(number, tz=timezone.utc)


def _float(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@require_GET
def trip_api(request):
    """GET /api/trip/ -> up to four labelled ways to get there.

    From: from=<station id>, or lat=&lon= (&from_name=)   To: to=<station id>, or to_lat=&to_lon= (&to_name=)
    Options: prefer=<line>, exclude=A,C, step_free=1, modes=subway,lirr,nycferry, avoid=bus,rail,ferry,
    max_walk=<metres> (to the first stop and from the last; options over it are marked, never hidden)
    """
    get = request.GET
    goal = get.get("to") or None
    start = get.get("from") or None
    lat, lon = _float(get.get("lat")), _float(get.get("lon"))
    to_lat, to_lon = _float(get.get("to_lat")), _float(get.get("to_lon"))
    location = (lat, lon) if start is None and lat is not None and lon is not None else None
    goal_point = (to_lat, to_lon) if goal is None and to_lat is not None and to_lon is not None else None
    if (goal is None and goal_point is None) or (start is None and location is None):
        return JsonResponse({"error": "Give a start (from, or lat and lon) and an end (to, or to_lat and to_lon)."}, status=400)
    modes = {m for m in get.get("modes", SUBWAY).split(",") if m in (SUBWAY, LIRR, NYCFERRY)} or set(DEFAULT_MODES)
    if "ferry" in avoid_param(get.get("avoid")):
        modes.discard(NYCFERRY)
    if not modes - {NYCFERRY}:
        modes.add(SUBWAY)  # the ferry adds to a trip; it never replaces the subway
    exclude = [r for r in get.get("exclude", "").split(",") if r]
    avoid = avoid_param(get.get("avoid"))
    max_walk_m = max_walk_param(get.get("max_walk"))
    if "rail" in avoid:
        modes = (modes - {LIRR}) or set(DEFAULT_MODES)
    try:
        from .mta import route_statuses
        problems = {route: entry["status"] for route, entry in route_statuses().items()}
    except Exception:  # live alerts are a bonus here; plan without them if the database is unhappy
        problems = {}
    depart, arrive_by = _when(get.get("depart")), _when(get.get("arrive_by"))
    from . import planned as planned_work  # a later trip plans with the alerts scheduled for then
    problems = planned_work.problems_for_trip(depart, arrive_by, problems)
    suspensions = planned_work.suspensions_for_trip(depart, arrive_by)  # both planners keep off them
    common = dict(
        goal=goal, start=start, location=location, prefer=get.get("prefer") or None,
        step_free=get.get("step_free") in ("1", "true"), goal_point=goal_point,
        start_name=get.get("from_name") or None, goal_name=get.get("to_name") or None,
        exclude=exclude, problems=problems,
    )
    def respond(answer):
        if "bus" not in avoid and (location is not None or goal_point is not None):
            from . import buses
            def long_access(option):
                legs = option.get("legs") or []
                if not legs:
                    return False
                # A long transfer inside the trip does not imply a missing feeder.
                return any(point is not None and leg.get("kind") == "walk" and leg.get("how") != "airtrain"
                           and leg.get("minutes", 0) >= 15
                           for point, leg in ((location, legs[0]), (goal_point, legs[-1])))

            options = answer.get("options", [])
            has_bus = any(o.get("bus") or any(leg.get("mode") == "bus" for leg in o.get("legs", []))
                          for o in options)
            if not has_bus and any(map(long_access, options)) and not buses.status()["ready"]:
                answer["bus_pending"] = True
        return JsonResponse(planned_work.annotate_trip(answer))

    result = None
    from . import lirr as lirr_timetable
    if LIRR not in modes or lirr_timetable.current() is not None:  # LIRR trips need its timetable
        from . import planner, timetable
        try:
            result = planner.plan_timed(**common, depart=depart, arrive_by=arrive_by, modes=modes,
                                        avoid=avoid, max_walk_m=max_walk_m,
                                        suspensions=suspensions)
        except Exception:  # never let the new engine take trip planning down
            import logging
            logging.getLogger(__name__).exception("timed planner failed; using typical times")
            result = None
        if result is not None:
            result["basis"] = "timetable"
            if not result["options"] and not result.get("no_service"):
                result = None
    if result is not None:
        stations = _stations()
        result["to"] = {"id": goal, "name": stations[goal]["name"]} if goal else _point_label(goal_point, get.get("to_name"))
        result["from"] = {"id": start, "name": stations[start]["name"]} if start else None
        result["fare"] = FARE_DOLLARS
        result["avoid"] = sorted(avoid)
        if common["step_free"]:  # say so plainly when there's no step-free option at all
            from . import accessibility
            result.setdefault("step_free_status", accessibility.NO_ROUTE)
        _airtrain_note(result, location, goal_point, start, goal, when=arrive_by or depart, arrive_by=arrive_by is not None,
                       step_free=common["step_free"])
        return respond(mark_walk_limit(result, max_walk_m))
    from . import accessibility
    a11y = accessibility.status(arrive_by or depart) if common["step_free"] else accessibility.Status()
    result = plan_trip(
        goal, start=start, location=location, prefer=get.get("prefer") or None,
        step_free=get.get("step_free") in ("1", "true"), modes=modes, goal_point=goal_point,
        start_name=get.get("from_name") or None, goal_name=get.get("to_name") or None,
        exclude=exclude, problems=problems, max_walk_m=max_walk_m, blocked=a11y.blocked,
        elevators_known=a11y.known, suspensions=suspensions,
        buses="bus" not in avoid, when=arrive_by or depart,  # CL-55: buses near a place far from the subway
        ferry="ferry" not in avoid,  # CL-57: the Staten Island Ferry, left out like the timed planner's
    )
    if result is None:
        return JsonResponse({"error": "Unknown station."}, status=404)
    result["avoid"] = sorted(avoid)
    _airtrain_note(result, location, goal_point, start, goal, when=arrive_by or depart,
                   step_free=common["step_free"])  # before the walk limit: the AirTrain isn't a walk
    mark_walk_limit(result, max_walk_m)
    if common["step_free"]:
        result["elevator_outages_considered"] = a11y.known
        result.setdefault("step_free_status", accessibility.NO_ROUTE)
    stations = _stations()
    result["to"] = {"id": goal, "name": stations[goal]["name"]} if goal else _point_label(goal_point, get.get("to_name"))
    result["from"] = {"id": start, "name": stations[start]["name"]} if start else None
    result["fare"] = FARE_DOLLARS
    result["basis"] = "typical"  # typical travel times (the timetable isn't loaded yet, or LIRR)
    result["timed"] = False
    return respond(result)


def _airtrain_note(result, location, goal_point, start=None, goal=None, when=None, arrive_by=False, step_free=False):
    """To or from the JFK terminals: the options that use the AirTrain say so, with its verified fare
    (airtrain.py). Options that reach the terminals another way (a bus) get no note. A trip that is only the
    AirTrain (between terminals, or to or from Howard Beach or Jamaica) gets that as its first option (CL-70).
    `when`: the time a timed answer plans from (or to, with `arrive_by`); typical answers have none."""
    import time

    from . import airtrain

    if not airtrain.info(location, goal_point):
        return
    airtrain.annotate(result, WALK_KM_PER_MIN * METERS_PER_KM / WALK_DETOUR)
    stations = _stations()

    def end(sid, point):
        if sid:
            return {"id": sid, "name": stations[sid]["name"]}
        return _point_label(point, None) if point else {"id": None}
    seconds = (when.timestamp() if when is not None else time.time()) if (result or {}).get("timed") else None
    airtrain.add_direct(result, end(start, location), end(goal, goal_point), stations,
                        lambda metres: walk_minutes(metres / METERS_PER_KM),
                        leave_at=None if arrive_by else seconds, arrive_at=seconds if arrive_by else None)
    if step_free and (result or {}).get("options"):
        # Grade again: the AirTrain-only option wasn't graded by the planner, and no AirTrain option is "verified"
        # (its elevators' outages aren't known to us). Codex on #273: T4 -> 198 step-free said "none".
        from . import accessibility
        a11y = accessibility.status(when)
        accessibility.grade_options(result["options"], a11y.blocked, a11y.known)
        result["step_free_status"] = airtrain.cap_step_free(result["options"])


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
    """GET /api/line/<route>/ -> every stop in order, with branches, transfers, accessibility and
    (from the timetable) when the line stops there."""
    data = strip_map(route.upper())
    if data is None:
        return JsonResponse({"error": "Unknown line."}, status=404)
    response = JsonResponse(data)
    # Before the timetable has loaded there are no service times yet: don't keep that answer long.
    subway = not is_rail(route.upper())
    response["Cache-Control"] = "public, max-age=3600" if (data["service_known"] or not subway) else "public, max-age=60"
    return response


def _is_rail_station(station_id):
    """An LIRR or Metro-North station (walk limits treat them apart from the subway's)."""
    return station_id in rail_stations()
