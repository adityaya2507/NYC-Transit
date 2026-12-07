"""Live train arrivals from the MTA's GTFS-realtime feeds ("next A in 3 min").

The MTA splits the subway into a few feeds by line. We download a feed at most once
every FEED_TTL_SECONDS, index every upcoming stop it lists, and answer from that.
"""
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from django.http import JsonResponse
from django.views.decorators.http import require_GET
from google.protobuf.message import DecodeError
from google.transit import gtfs_realtime_pb2

from .mta import ROUTE_ALIASES
from .stations import catalog, station_by_id

FEED_BASE = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/"
FEEDS = {
    "nyct%2Fgtfs": ["1", "2", "3", "4", "5", "6", "7", "GS"],
    "nyct%2Fgtfs-ace": ["A", "C", "E", "H"],
    "nyct%2Fgtfs-bdfm": ["B", "D", "F", "M", "FS"],
    "nyct%2Fgtfs-g": ["G"],
    "nyct%2Fgtfs-jz": ["J", "Z"],
    "nyct%2Fgtfs-l": ["L"],
    "nyct%2Fgtfs-nqrw": ["N", "Q", "R", "W"],
    "nyct%2Fgtfs-si": ["SI"],
}
FEED_FOR_ROUTE = {route: feed for feed, routes in FEEDS.items() for route in routes}
FEED_TTL_SECONDS = 30
FEED_TIMEOUT_SECONDS = 10
PAST_GRACE_SECONDS = 30  # a train "arriving" a few seconds ago is still at the platform
LOOKAHEAD_MINUTES = 60
PER_DIRECTION = 6
NORTH, SOUTH = "N", "S"
# The realtime feed calls the shuttles by other names.
FEED_ROUTE_NAMES = {"S": "GS", "SS": "SI", "SIR": "SI", **ROUTE_ALIASES}

_cache = {}  # feed -> (fetched_at, {stop_id: [(epoch, route, last_stop)]})
_lock = threading.Lock()


def fetch_feed(feed):
    """Download one feed's raw protobuf bytes (network call)."""
    request = urllib.request.Request(FEED_BASE + feed, headers={"User-Agent": "nyc-transit-class-project"})
    with urllib.request.urlopen(request, timeout=FEED_TIMEOUT_SECONDS) as response:
        return response.read()


def parse_feed(raw):
    """{stop_id ("127N"): [(epoch seconds, route, last stop id), ...]} for every trip in the feed."""
    message = gtfs_realtime_pb2.FeedMessage()
    message.ParseFromString(raw)
    index = {}
    for entity in message.entity:
        if not entity.HasField("trip_update"):
            continue
        update = entity.trip_update
        route = update.trip.route_id
        route = FEED_ROUTE_NAMES.get(route, route)
        stops = update.stop_time_update
        if not stops:
            continue
        last_stop = stops[-1].stop_id[:-1] if stops[-1].stop_id[-1:] in (NORTH, SOUTH) else stops[-1].stop_id
        for stop in stops:
            when = stop.arrival.time or stop.departure.time
            if when:
                index.setdefault(stop.stop_id, []).append((when, route, last_stop))
    return index


def feed_index(feed):
    """The parsed feed, downloaded again only when the cached copy is older than the TTL."""
    now = time.time()
    with _lock:
        cached = _cache.get(feed)
        if cached and now - cached[0] < FEED_TTL_SECONDS:
            return cached[1]
    index = parse_feed(fetch_feed(feed))
    with _lock:
        _cache[feed] = (time.time(), index)
    return index


def _names():
    return {g: s["name"] for s in catalog()["stations"] for g in s["gtfs_stop_ids"]}


def station_arrivals(station, now=None):
    """{"N": [...], "S": [...]}: the next trains at a station, each {route, toward, minutes}."""
    now = now or time.time()
    feeds = sorted({FEED_FOR_ROUTE[r] for r in station["lines"] if r in FEED_FOR_ROUTE})
    errors = 0
    indexes = []
    with ThreadPoolExecutor(max_workers=max(1, len(feeds))) as pool:
        for result in pool.map(_safe_index, feeds):
            if result is None:
                errors += 1
            else:
                indexes.append(result)
    names = _names()
    found = {NORTH: [], SOUTH: []}
    for index in indexes:
        for stop in station["gtfs_stop_ids"]:
            for direction in (NORTH, SOUTH):
                for when, route, last_stop in index.get(stop + direction, []):
                    minutes = (when - now) / 60
                    if -PAST_GRACE_SECONDS / 60 <= minutes <= LOOKAHEAD_MINUTES and last_stop != stop:
                        found[direction].append({
                            "route": route,
                            "toward": names.get(last_stop, last_stop),
                            "minutes": max(0, round(minutes)),
                            "at": int(when),
                        })
    for direction in found:
        found[direction] = sorted(found[direction], key=lambda a: a["at"])[:PER_DIRECTION]
    return {"arrivals": found, "updated": int(now), "complete": errors == 0, "available": bool(indexes) or not feeds}


def _safe_index(feed):
    try:
        return feed_index(feed)
    except (OSError, DecodeError, ValueError):
        return None


@require_GET
def arrivals_api(request):
    """GET /api/arrivals/?station=ID -> next trains each way, from the live feeds."""
    station = station_by_id(request.GET.get("station", ""))
    if station is None:
        return JsonResponse({"error": "Unknown station."}, status=404)
    data = station_arrivals(station)
    data["station"] = {"id": station["id"], "name": station["name"]}
    response = JsonResponse(data)
    response["Cache-Control"] = "no-store"
    return response
