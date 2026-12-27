"""Data for the subway map: station points and a simplified shape for every line.

The station catalog has no track geometry, so each line is drawn by connecting its
stations in order. The MTA numbers stops along each trunk (A02, A03 ... A65), so
sorting a line's stops within a trunk gives the order; separate trunks (the F on
Queens Blvd and on 6 Av, say) are then joined at their closest ends. That's close
enough for a status map, not a track diagram.

`python manage.py build_map_data` writes the result to data/route_paths.json.
"""
import json
import math
import re
import threading
from functools import lru_cache
from pathlib import Path

from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET

from .stations import catalog

ROUTE_PATHS_PATH = Path(__file__).with_name("data") / "route_paths.json"
SPLIT_KM = 4.0  # a gap this long between "neighbouring" stops means two branches, not one track
EARTH_RADIUS_KM = 6371.0
STOP_ID = re.compile(r"^([A-Z]*)(\d+)$")


def distance_km(a, b):
    """Great-circle distance between two (lat, lon) points."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(h))


def _trunk(stop_id):
    """'A27' -> ('A', 27), '127' -> ('1', 127), anything else -> None."""
    match = STOP_ID.match(stop_id)
    if not match:
        return None
    letters, digits = match.groups()
    return (letters or digits[0], int(digits))


def _segments(stations):
    """Split one line's stations into runs of consecutive stops along a trunk."""
    members = {}  # trunk -> number of this line's stations with a stop on it
    for station in stations:
        for trunk in {_trunk(s)[0] for s in station["gtfs_stop_ids"] if _trunk(s)}:
            members[trunk] = members.get(trunk, 0) + 1
    by_trunk = {}
    for station in stations:
        stops = [_trunk(s) for s in station["gtfs_stop_ids"] if _trunk(s)]
        if not stops:
            continue
        # A complex like Times Sq has stops on five trunks: use the one this line mostly runs on.
        trunk, number = max(stops, key=lambda stop: (members[stop[0]], stop[0]))
        by_trunk.setdefault(trunk, []).append((number, station))
    segments = []
    for trunk in sorted(by_trunk):
        run = []
        for _, station in sorted(by_trunk[trunk], key=lambda item: item[0]):
            point = (station["lat"], station["lon"])
            if run and distance_km(run[-1][1], point) > SPLIT_KM:
                segments.append(run)
                run = []
            run.append((station["id"], point))
        segments.append(run)
    return segments


def _join(segments):
    """Connect the runs with the shortest links (a minimum spanning tree over run ends)."""
    links = []
    joined = {0}
    while len(joined) < len(segments):
        best = None
        for i in joined:
            for j in range(len(segments)):
                if j in joined:
                    continue
                for a in (segments[i][0], segments[i][-1]):
                    for b in (segments[j][0], segments[j][-1]):
                        d = distance_km(a[1], b[1])
                        if best is None or d < best[0]:
                            best = (d, j, a[0], b[0])
        _, j, a, b = best
        joined.add(j)
        links.append([a, b])
    return links


def build_route_paths(stations):
    """{route: [[station ids along one stretch], ...]} for every line in the catalog."""
    routes = sorted({r for s in stations for r in s["lines"]})
    paths = {}
    for route in routes:
        on_line = [s for s in stations if route in s["lines"] and "lat" in s]
        segments = _segments(on_line)
        if not segments:
            continue
        paths[route] = [[sid for sid, _ in run] for run in segments] + _join(segments)
    return paths


@lru_cache(maxsize=1)
def route_paths():
    return json.loads(ROUTE_PATHS_PATH.read_text())["paths"]


def _serialize_map():
    stations = [
        {key: s[key] for key in ("id", "name", "borough", "lines", "accessibility", "lat", "lon")}
        for s in catalog()["stations"]
        if "lat" in s
    ]
    from .transit import lines, lirr_names, lirr_with_transfers, mnr_names, mnr_with_transfers  # here, not at the top: transit imports distance_km from this module

    # Real track shapes where we have them; the station-to-station paths are the fallback.
    shapes = {route: [p["shape"] for p in patterns] for route, patterns in lines().items()}
    keys = ("id", "name", "borough", "lines", "accessibility", "lat", "lon", "subway", "kind")
    lirr = [{key: s[key] for key in keys} for s in lirr_with_transfers()]
    mnr = [{key: s[key] for key in keys} for s in mnr_with_transfers()]
    return JsonResponse({"stations": stations + lirr + mnr, "paths": route_paths(), "shapes": shapes, "lirr": lirr_names(), "mnr": mnr_names()}).content


# One immutable body per worker. Only static files contribute to this endpoint.
_payload_lock = threading.Lock()
_payload = None


def _version(path):
    try:
        stat = path.stat()
    except FileNotFoundError:
        return None
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def _versions():
    from . import lirr, mnr, stations, transit

    return tuple(_version(p) for p in (stations.CATALOG_PATH, ROUTE_PATHS_PATH, transit.TRANSIT_PATH,
                                       lirr.BUNDLED_PATH, mnr.BUNDLED_PATH))


def _refresh_sources(previous, current):
    """A file can be replaced by a management command in a different process."""
    from . import mnr, transit

    stations, paths, lines, lirr, metro = (a != b for a, b in zip(previous, current))
    if stations:
        catalog.cache_clear()
    if paths:
        route_paths.cache_clear()
    if lines or lirr:
        transit.load_transit.cache_clear()  # LIRR map geometry is compiled into transit.json
    if metro:
        mnr.reset()
    if lines or lirr or metro:
        transit.lines.cache_clear()
    if stations or lines or lirr:
        transit.lirr_with_transfers.cache_clear()
    if stations or metro:
        transit.mnr_with_transfers.cache_clear()


def _map_bytes():
    global _payload
    # Hold through the first build. functools.lru_cache alone can run a cold
    # builder once per concurrent request. Exceptions leave the lock reusable.
    with _payload_lock:
        versions = _versions()
        for _ in range(2):
            if _payload is not None:
                previous, body = _payload
                if previous != versions:
                    _refresh_sources(previous, versions)
                elif body is not None:
                    return body
            # Remember which source caches may be populated even if a build fails.
            _payload = versions, None
            body = _serialize_map()
            current = _versions()
            if current == versions:
                _payload = versions, body
                break
            # Retry once if a file changed mid-build. Never cache a torn read.
            versions = current
        return body


@require_GET
def map_api(request):
    """Serve a fresh response so no request-specific headers are shared."""
    response = HttpResponse(_map_bytes(), content_type="application/json")
    response["Cache-Control"] = "public, max-age=3600"  # only changes when the catalog does
    return response
