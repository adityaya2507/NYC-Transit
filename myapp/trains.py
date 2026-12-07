"""Where the trains are: estimated positions from the MTA's live feeds.

The subway feeds don't send GPS. For each train they say which stop it's at or heading
to, and when it's expected at every stop ahead. So a position is an estimate: the train
is somewhere on the track between its last stop and its next one, and we place it by how
much of that hop's time has passed. Everything this returns is marked "estimated".

GET /api/trains/ -> {"trains": [...], "feeds": {...}, "updated": epoch}
"""
import time

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from . import transit as tr
from .timetable import ROUTE_NAMES

STALE_SECONDS = 3 * 60  # feed older than this: positions are marked stale
DROP_SECONDS = 10 * 60  # older than this: not shown at all
AT_STATION_SECONDS = 10  # this close to a stop's time, the train is "at" the stop
DEPART_GRACE_SECONDS = 30  # a stop counts as still ahead until this long after its time
UPCOMING_SHOWN = 6
STOPPED_AT = 1  # GTFS-rt VehicleStopStatus
DEFAULT_HOP_SECONDS = 120
TERMINAL_SHOWN_SECONDS = 120  # a train at its first stop shows up this long before it leaves
COORD_DECIMALS = 5


def _pattern_path(route, a, b):
    """Track points from station a to station b on `route` (either direction), or a straight line."""
    for pattern in tr.lines().get(route, []):
        stops = pattern["stops"]
        if a in stops and b in stops:
            i, j = pattern["at"][stops.index(a)], pattern["at"][stops.index(b)]
            pts = pattern["shape"][min(i, j):max(i, j) + 1]
            return pts if i <= j else pts[::-1]
    sa, sb = tr.station(a), tr.station(b)
    if sa and sb and "lat" in sa and "lat" in sb:
        return [[sa["lat"], sa["lon"]], [sb["lat"], sb["lon"]]]
    return []


def _previous_station(route, direction, station_id):
    """The stop a train on `route` going `direction` makes just before `station_id`, and the usual hop time."""
    for pattern in tr.lines().get(route, []):
        stops = pattern["stops"]
        if station_id not in stops:
            continue
        i = stops.index(station_id)
        j = i - 1 if direction == tr.NORTH else i + 1
        if 0 <= j < len(stops):
            seconds = abs(pattern["mins"][i] - pattern["mins"][j]) * 60
            return stops[j], max(30, seconds)
    return None, DEFAULT_HOP_SECONDS


def estimate(trip, vehicle, by_gtfs, now):
    """One train's estimated position, or None if it isn't running yet / is done."""
    route = ROUTE_NAMES.get(trip["route"], trip["route"])
    ahead = []
    for stop_id, departs, arrives in trip["stops"]:
        sid = by_gtfs.get(stop_id.rstrip("NS"))
        if sid and (not ahead or ahead[-1][0] != sid) and departs >= now - DEPART_GRACE_SECONDS:
            ahead.append((sid, arrives, departs))
    if not ahead:
        return None
    nxt, arr, dep_next = ahead[0]
    direction = trip["dir"]
    vehicle_stop = by_gtfs.get((vehicle or {}).get("stop", "").rstrip("NS"))
    origin = trip.get("origin")
    first_listed = by_gtfs.get(trip["stops"][0][0].rstrip("NS"))
    at_origin = nxt == first_listed and arr > now and not vehicle
    if at_origin and arr - now > TERMINAL_SHOWN_SECONDS:
        return None  # waiting at the terminal (or not sent out yet): not on its way, so not drawn
    status = "moving"
    prev, hop = _previous_station(route, direction, nxt)
    if (vehicle and vehicle.get("status") == STOPPED_AT and vehicle_stop == nxt) or arr - AT_STATION_SECONDS <= now <= dep_next or prev is None or at_origin:
        status = "at_station"
        path = _pattern_path(route, nxt, nxt) or []
        st = tr.station(nxt)
        path = [[st["lat"], st["lon"]]] if st and "lat" in st else path
        leave, reach = now, now
    else:
        reach = arr
        leave = arr - hop
        if now < leave:  # running late on this hop: it's still in the hop, near the start
            leave = now - 1
        path = _pattern_path(route, prev, nxt)
    if not path:
        return None
    sign = tr.station_name(by_gtfs.get(trip["last"], trip["last"]))
    return {
        "id": trip["id"],
        "route": route,
        # The MTA runs some 6 and 7 trains as express (6X, 7X: the diamond bullet).
        "express": trip["route"] != route and trip["route"].endswith("X"),
        "dir": direction,
        "toward": sign,
        "status": status,
        "prev": {"id": prev, "name": tr.station_name(prev)} if prev and status == "moving" else None,
        "next": {"id": nxt, "name": tr.station_name(nxt), "at": int(arr)},
        "leave": int(leave),
        "reach": int(reach),
        "path": [[round(p[0], COORD_DECIMALS), round(p[1], COORD_DECIMALS)] for p in path],
        "upcoming": [{"id": sid, "name": tr.station_name(sid), "at": int(a)} for sid, a, _ in ahead[:UPCOMING_SHOWN]],
        "reported": (vehicle or {}).get("at"),
    }


def all_trains(now=None, routes=None):
    from .arrivals import FEEDS, LIRR_FEED, feed_age, feed_data

    now = now or time.time()
    by_gtfs = {g: s["id"] for s in tr.catalog()["stations"] for g in s["gtfs_stop_ids"]}
    trains, feeds = [], {}
    for feed, feed_routes in FEEDS.items():
        if feed == LIRR_FEED or (routes and not set(routes) & set(feed_routes)):
            continue
        try:
            data = feed_data(feed)
        except Exception:
            feeds[feed] = {"ok": False}
            continue
        age = now - data["timestamp"] if data.get("timestamp") else feed_age(feed, now)
        stale = age is None or age > STALE_SECONDS
        feeds[feed] = {"ok": True, "age": None if age is None else int(age), "stale": stale}
        if age is not None and age > DROP_SECONDS:
            continue
        for trip in data["trips"]:
            route = ROUTE_NAMES.get(trip["route"], trip["route"])
            if routes and route not in routes:
                continue
            train = estimate(trip, data["vehicles"].get(trip["id"]), by_gtfs, now)
            if train:
                train["stale"] = stale
                trains.append(train)
    return {"trains": trains, "feeds": feeds, "updated": int(now), "estimated": True}


@require_GET
def trains_api(request):
    """GET /api/trains/ (optionally ?routes=A,C) -> estimated positions of every tracked train."""
    routes = [r for r in request.GET.get("routes", "").upper().split(",") if r]
    response = JsonResponse(all_trains(routes=routes or None))
    response["Cache-Control"] = "no-store"
    return response
