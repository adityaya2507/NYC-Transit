"""Rebuild data/transit.json (real track shapes, stop order and travel times) from MTA GTFS.

Point it at an unzipped copy of the MTA's static subway feed
(https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip):

    python manage.py build_transit_data --gtfs-dir path/to/gtfs_subway

Only routes.txt, trips.txt, stop_times.txt and shapes.txt are read, so a trimmed feed
with one trip per pattern works too.
"""
import csv
import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from myapp.map_data import distance_km
from myapp.mta import SUBWAY_ROUTES
from myapp.stations import catalog
from myapp.transit import TRANSIT_PATH, load_transit

SOURCE = "https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip"
SIMPLIFY_KM = 0.008  # drop shape points that move the line less than ~8 m
COORD_DECIMALS = 5
# Lines with no pattern of their own in the feed borrow one from a sibling line,
# keeping only the stations they serve (the Z skips stops the J makes).
BORROW = {"Z": "J"}
MIDDAY_SECONDS = 13 * 3600  # a trip near midday describes normal service best


def _seconds(clock):
    hours, minutes, seconds = (int(part) for part in clock.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def _read(gtfs_dir, name):
    with open(Path(gtfs_dir) / name, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def simplify(points, tolerance_km=SIMPLIFY_KM, always=()):
    """Douglas-Peucker: keep the points that matter to the line's shape (and every index in `always`).

    Returns the kept points and, for each index in `always`, where it ended up.
    """
    if len(points) < 3:
        return list(points), [min(i, len(points) - 1) for i in always]
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    for i in always:
        keep[i] = True
    anchors = [i for i, k in enumerate(keep) if k]
    stack = list(zip(anchors, anchors[1:]))
    while stack:
        first, last = stack.pop()
        a, b = points[first], points[last]
        best, best_index = 0.0, None
        for i in range(first + 1, last):
            d = _off_line_km(points[i], a, b)
            if d > best:
                best, best_index = d, i
        if best_index is not None and best > tolerance_km:
            keep[best_index] = True
            stack += [(first, best_index), (best_index, last)]
    new_index = {}
    kept = []
    for i, (p, k) in enumerate(zip(points, keep)):
        if k:
            new_index[i] = len(kept)
            kept.append(p)
    return kept, [new_index[i] for i in always]


def _off_line_km(p, a, b):
    """Distance from p to segment a-b, on a flat local projection (fine at city scale)."""
    scale = 111.32  # km per degree of latitude
    cos_lat = 0.7566  # cos(40.7 deg): New York
    px, py = (p[1] - a[1]) * scale * cos_lat, (p[0] - a[0]) * scale
    bx, by = (b[1] - a[1]) * scale * cos_lat, (b[0] - a[0]) * scale
    length2 = bx * bx + by * by
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, (px * bx + py * by) / length2))
    dx, dy = px - t * bx, py - t * by
    return (dx * dx + dy * dy) ** 0.5


def stop_indexes(shape, points):
    """For each station point (in order), the index of the nearest shape point at or after the previous one."""
    indexes, start = [], 0
    for point in points:
        best = min(range(start, len(shape)), key=lambda i: distance_km(shape[i], point))
        indexes.append(best)
        start = best
    return indexes


def _contains(longer, shorter):
    """True if `shorter` appears as one unbroken run inside `longer`."""
    n = len(shorter)
    return any(longer[i:i + n] == shorter for i in range(len(longer) - n + 1))


def build(gtfs_dir):
    stations = catalog()["stations"]
    by_gtfs = {g: s for s in stations for g in s["gtfs_stop_ids"]}
    trips = [t for t in _read(gtfs_dir, "trips.txt") if t["route_id"] in SUBWAY_ROUTES]
    times = {}
    for row in _read(gtfs_dir, "stop_times.txt"):
        times.setdefault(row["trip_id"], []).append(row)
    shapes = {}
    for row in _read(gtfs_dir, "shapes.txt"):
        shapes.setdefault(row["shape_id"], []).append(
            (int(row["shape_pt_sequence"]), float(row["shape_pt_lat"]), float(row["shape_pt_lon"]))
        )

    found = {}  # route -> [(daytime?, pattern)]
    for trip in trips:
        rows = sorted(times.get(trip["trip_id"], []), key=lambda r: int(r["stop_sequence"]))
        if len(rows) < 2:
            continue
        route = trip["route_id"]
        start = _seconds(rows[0]["departure_time"])
        stops, mins = [], []
        for row in rows:
            station = by_gtfs.get(row["stop_id"].rstrip("NS"))
            # Night trips make extra stops; keep only the stations this line serves by day.
            if station is None or route not in station["lines"] or (stops and stops[-1] == station["id"]):
                continue
            stops.append(station["id"])
            mins.append(round((_seconds(row["arrival_time"]) - start) / 60, 1))
        if len(stops) < 2:
            continue
        mins = [round(m - mins[0], 1) for m in mins]
        shape = [(lat, lon) for _, lat, lon in sorted(shapes.get(trip["shape_id"], []))]
        if trip["direction_id"] == "1":  # store everything in the northbound ("N") order
            stops.reverse()
            mins = [round(mins[-1] - m, 1) for m in reversed(mins)]
            shape.reverse()
        found.setdefault(route, []).append((abs(start - MIDDAY_SECONDS), {"stops": stops, "mins": mins, "shape": shape}))

    for route, parent in BORROW.items():
        if route in SUBWAY_ROUTES and route not in found and parent in found:
            serves = {s["id"] for s in stations if route in s["lines"]}
            for off_midday, pattern in found[parent]:
                keep = [i for i, sid in enumerate(pattern["stops"]) if sid in serves]
                if len(keep) >= 2:
                    found.setdefault(route, []).append((off_midday, {
                        "stops": [pattern["stops"][i] for i in keep],
                        "mins": [round(pattern["mins"][i] - pattern["mins"][keep[0]], 1) for i in keep],
                        "shape": pattern["shape"],
                    }))

    point = {s["id"]: (s["lat"], s["lon"]) for s in stations if "lat" in s}
    lines = {}
    for route in SUBWAY_ROUTES:
        # One pattern per pair of end stations: the trip closest to midday (night trains
        # take other tracks and make other stops).
        by_ends = {}
        for off_midday, pattern in sorted(found.get(route, []), key=lambda item: item[0]):
            by_ends.setdefault((pattern["stops"][0], pattern["stops"][-1]), pattern)
        candidates = sorted(by_ends.values(), key=lambda p: -len(p["stops"]))
        kept = []
        for pattern in candidates:
            if any(_contains(other["stops"], pattern["stops"]) for other in kept):
                continue
            raw = pattern["shape"] or [point[sid] for sid in pattern["stops"]]
            # Each station's spot on the track is kept, so a trip can be cut out exactly at its stops.
            shape, at = simplify(raw, always=stop_indexes(raw, [point[sid] for sid in pattern["stops"]]))
            shape = [[round(lat, COORD_DECIMALS), round(lon, COORD_DECIMALS)] for lat, lon in shape]
            kept.append({"stops": pattern["stops"], "mins": pattern["mins"], "shape": shape, "at": at})
        if kept:
            lines[route] = kept
    if len(lines) < len(SUBWAY_ROUTES) - 2:
        raise ValueError(f"Only found {len(lines)} lines in the feed")
    return {
        "note": "Generated by `python manage.py build_transit_data`. Do not edit by hand.",
        "source": SOURCE,
        "lines": lines,
    }


# ---------- Long Island Rail Road ----------

LIRR_PREFIX = "LIRR-"  # route ids "LIRR-9" (Port Washington Branch), so they never clash with subway lines
LIRR_STATION_PREFIX = "L"  # station ids "L237" (Penn Station), so they never clash with subway stations
LIRR_SKIP_ROUTES = {"11"}  # Belmont Park: event trains only
LIRR_MIDDAY_WINDOW_SECONDS = 4 * 3600  # trips within 4 h of midday describe normal service
DEFAULT_RAIL_COLOR = "0039A6"  # MTA blue, for a route the feed gives no colour


def _clean(row):
    return {k.strip().strip('"'): (v or "").strip().strip('"') for k, v in row.items()}


def build_lirr(gtfs_dir):
    """{"stations": {id: {...}}, "lines": {route: [pattern]}, "names": {route: {...}}} from the LIRR feed."""
    return build_rail(gtfs_dir, LIRR_PREFIX, LIRR_STATION_PREFIX, LIRR_SKIP_ROUTES)


def _distance_from(point):
    return lambda stop: distance_km((float(stop["stop_lat"]), float(stop["stop_lon"])), point)


def build_rail(gtfs_dir, route_prefix, station_prefix, skip_routes=(), city_end=None):
    """Stations, line patterns and names from a commuter-rail GTFS (LIRR, Metro-North).

    Every pattern is stored outbound (away from the city). With `city_end` = (lat, lon) the
    direction comes from geography (the end nearer that point is the city end); without it,
    from GTFS direction_id 1 = inbound (the LIRR's convention).
    """
    rows = lambda name: [_clean(r) for r in _read(gtfs_dir, name)]
    stops = {r["stop_id"]: r for r in rows("stops.txt")}
    routes = {r["route_id"]: r for r in rows("routes.txt") if r["route_id"] not in skip_routes}
    times = {}
    for row in rows("stop_times.txt"):
        times.setdefault(row["trip_id"], []).append(row)
    shapes = {}
    if (Path(gtfs_dir) / "shapes.txt").exists():  # optional in GTFS; without it lines run stop to stop
        for row in rows("shapes.txt"):
            shapes.setdefault(row["shape_id"], []).append(
                (int(row["shape_pt_sequence"]), float(row["shape_pt_lat"]), float(row["shape_pt_lon"]))
            )
    from_city = _distance_from(city_end) if city_end else None
    station_id = lambda stop_id: station_prefix + stop_id
    best = {}  # (route, first, last) -> (score, pattern)
    for trip in rows("trips.txt"):
        if trip["route_id"] not in routes:
            continue
        stop_rows = sorted(times.get(trip["trip_id"], []), key=lambda r: int(r["stop_sequence"]))
        if len(stop_rows) < 2:
            continue
        start = _seconds(stop_rows[0]["departure_time"])
        ids = [station_id(r["stop_id"]) for r in stop_rows]
        mins = [round((_seconds(r["arrival_time"]) - start) / 60, 1) for r in stop_rows]
        shape = [(lat, lon) for _, lat, lon in sorted(shapes.get(trip.get("shape_id", ""), []))]
        if from_city:
            inbound = from_city(stops[stop_rows[-1]["stop_id"]]) < from_city(stops[stop_rows[0]["stop_id"]])
        else:
            inbound = trip.get("direction_id") == "1"
        if inbound:  # store everything outbound (away from the city)
            ids.reverse()
            mins = [round(mins[-1] - m, 1) for m in reversed(mins)]
            shape.reverse()
        # Prefer midday trips, and among those the one making the most stops (the local).
        score = (abs(start - MIDDAY_SECONDS) <= LIRR_MIDDAY_WINDOW_SECONDS, len(ids), -abs(start - MIDDAY_SECONDS))
        key = (trip["route_id"], ids[0], ids[-1])
        if key not in best or score > best[key][0]:
            best[key] = (score, {"stops": ids, "mins": mins, "shape": shape})

    stations = {}
    for stop_id, stop in stops.items():
        stations[station_id(stop_id)] = {
            "id": station_id(stop_id), "name": stop["stop_name"], "lines": [],
            "lat": round(float(stop["stop_lat"]), COORD_DECIMALS), "lon": round(float(stop["stop_lon"]), COORD_DECIMALS),
            "gtfs_stop_ids": [stop_id], "accessible": stop.get("wheelchair_boarding") == "1",
        }
    lines = {}
    for (route_id, _, _), (_, pattern) in sorted(best.items()):
        route = route_prefix + route_id
        kept = lines.setdefault(route, [])
        if any(_contains(other["stops"], pattern["stops"]) for other in kept):
            continue
        point = [(stations[sid]["lat"], stations[sid]["lon"]) for sid in pattern["stops"]]
        raw = pattern["shape"] or point
        shape, at = simplify(raw, always=stop_indexes(raw, point))
        shape = [[round(lat, COORD_DECIMALS), round(lon, COORD_DECIMALS)] for lat, lon in shape]
        kept.append({"stops": pattern["stops"], "mins": pattern["mins"], "shape": shape, "at": at})
        for sid in pattern["stops"]:
            if route not in stations[sid]["lines"]:
                stations[sid]["lines"].append(route)
    # Longer patterns first; drop any that turned out to be part of a longer one.
    for route, patterns in lines.items():
        patterns.sort(key=lambda p: -len(p["stops"]))
        lines[route] = [p for i, p in enumerate(patterns) if not any(_contains(o["stops"], p["stops"]) for o in patterns[:i])]
    names = {route_prefix + rid: {"name": r.get("route_long_name") or r.get("route_short_name") or rid,
                                  "color": "#" + (r.get("route_color") or DEFAULT_RAIL_COLOR)} for rid, r in routes.items()}
    used = {sid: s for sid, s in stations.items() if s["lines"]}
    return {"stations": used, "lines": lines, "names": names}


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--gtfs-dir", required=True, help="Folder with the unzipped subway GTFS .txt files")
        parser.add_argument("--lirr-dir", help="Folder with the unzipped LIRR GTFS (gtfslirr.zip)")

    def handle(self, *args, **options):
        try:
            data = build(options["gtfs_dir"])
            if options["lirr_dir"]:
                data["lirr"] = build_lirr(options["lirr_dir"])
        except (OSError, KeyError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        TRANSIT_PATH.write_text(json.dumps(data, separators=(",", ":")) + "\n")
        load_transit.cache_clear()
        missing = [r for r in SUBWAY_ROUTES if r not in data["lines"]]
        self.stdout.write(f"Built {len(data['lines'])} lines" + (f" (no data for {', '.join(missing)})" if missing else ""))
