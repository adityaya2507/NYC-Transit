"""Live train arrivals from the MTA's GTFS-realtime feeds ("next A in 3 min").

The MTA splits the subway into a few feeds by line. We download a feed at most once
every FEED_TTL_SECONDS, index every upcoming stop it lists, and answer from that.
"""
import re
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from django.http import JsonResponse
from django.views.decorators.http import require_GET
from google.protobuf.message import DecodeError
from google.transit import gtfs_realtime_pb2

from .mta import ROUTE_ALIASES
from .httpfetch import MAX_FEED_BYTES, read_capped
from .stations import catalog
from .transit import direction_between, lirr_stations, mnr_stations
from .transit import station as find_station

LIRR_STATION = "L"  # LIRR station ids are "L" + the feed's stop id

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
    "lirr%2Fgtfs-lirr": [f"LIRR-{n}" for n in range(1, 13)],
    # Metro-North: route ids 1-6 and the static feed's stop ids (checked against the live feed on 23 Dec 2026).
    "mnr%2Fgtfs-mnr": [f"MNR-{n}" for n in range(1, 7)],
}
LIRR_FEED = "lirr%2Fgtfs-lirr"
MNR_FEED = "mnr%2Fgtfs-mnr"
LIRR_ROUTE_PREFIX = "LIRR-"  # the LIRR feed numbers its branches 1-12, which would clash with the 1 train
# Railroad feeds: (route prefix, station id prefix). Their stop ids have no N/S on the end.
RAIL_FEEDS = {LIRR_FEED: (LIRR_ROUTE_PREFIX, LIRR_STATION), MNR_FEED: ("MNR-", "MN")}
FEED_FOR_ROUTE = {route: feed for feed, routes in FEEDS.items() for route in routes}
FEED_TTL_SECONDS = 30
FEED_TIMEOUT_SECONDS = 10
PAST_GRACE_SECONDS = 30  # a train "arriving" a few seconds ago is still at the platform
LOOKAHEAD_MINUTES = 60
PER_DIRECTION = 6
MAX_LINES_PARAM = 8  # /api/arrivals/?lines=: a ride's line and its "or" lines; more is not a ride (CL-45)
LINE_ID = re.compile(r"^[A-Za-z0-9]{1,4}$")  # a subway line id ("A", "6X", "FS"); anything else is ignored
NORTH, SOUTH = "N", "S"
# The realtime feed calls the shuttles by other names.
FEED_ROUTE_NAMES = {"S": "GS", "SS": "SI", "SIR": "SI", **ROUTE_ALIASES}
# GTFS-realtime schedule_relationship values for service that will NOT run (BUG-38). Written as numbers
# because older protobuf bindings have no DELETED.
TRIP_CANCELED, TRIP_DELETED = 3, 7
NOT_RUNNING = {TRIP_CANCELED, TRIP_DELETED}
STOP_SKIPPED = 1

_cache = {}  # feed -> (fetched_at, {stop_id: [(epoch, route, last_stop)]})
_lock = threading.Lock()


def fetch_feed(feed):
    """Download one feed's raw protobuf bytes (network call)."""
    request = urllib.request.Request(FEED_BASE + feed, headers={"User-Agent": "nyc-transit-class-project"})
    with urllib.request.urlopen(request, timeout=FEED_TIMEOUT_SECONDS) as response:
        return read_capped(response, MAX_FEED_BYTES)


def parse_feed(raw, route_prefix="", station_prefix=LIRR_STATION):
    """{stop_id ("127N"): [(epoch seconds, route, last stop id), ...]} for every trip in the feed.

    LIRR stop ids have no N/S on the end, so for those the direction is worked out
    from the line's stop order (N = away from the city).
    """
    return parse_feed_full(raw, route_prefix, station_prefix)["index"]


def _origin_seconds(trip_id):
    """MTA trip ids start with the scheduled origin time in hundredths of a minute: "043700_2..S26R" = 7:17."""
    head = trip_id.split("_", 1)[0]
    return int(head) * 60 // 100 if head.isdigit() else None


def _direction(trip_id, stops):
    """"N"/"S" of a subway trip, from its stops or else its id ("043700_2..S26R"), or ""."""
    for stop in stops:
        if stop.stop_id[-1:] in (NORTH, SOUTH):
            return stop.stop_id[-1:]
    side = trip_id.partition("..")[2][:1]
    return side if side in (NORTH, SOUTH) else ""


def parse_feed_full(raw, route_prefix="", station_prefix=LIRR_STATION):
    """Everything we use from one feed:

    index:    {stop_id: [(epoch, route, last stop id)]} (station boards)
    trips:    [{"id", "route", "dir", "origin", "stops": [(gtfs stop id, epoch)]}] (trip planner, trains)
    vehicles: {trip id: {"stop", "status", "at"}} (where the train last reported)
    cancelled: [{"id", "route", "dir", "origin", "date"}] subway trips that won't run, so the planner can
              drop their timetable copy too
    rail_cancelled: [{"id", "route", "date"}] the same for a railroad feed (route_prefix given): LIRR and
              Metro-North trip ids are their static GTFS ids
    timestamp: when the MTA made the feed

    Cancelled trips and skipped stops are left out of index and trips: a train that skips a stop must
    not be shown (or boarded) there, and "toward" is the last stop it really makes.
    """
    message = gtfs_realtime_pb2.FeedMessage()
    message.ParseFromString(raw)
    # Protobuf can decode zero bytes as a default message. A valid empty service
    # update still has a versioned header and must clear obsolete predictions.
    if not message.header.gtfs_realtime_version.strip():
        raise ValueError("missing GTFS-RT feed version")
    index, trips, vehicles, cancelled, rail_cancelled = {}, [], {}, [], []
    for entity in message.entity:
        if entity.HasField("vehicle"):
            v = entity.vehicle
            vehicles[v.trip.trip_id] = {"stop": v.stop_id, "status": int(v.current_status), "at": int(v.timestamp)}
        if not entity.HasField("trip_update"):
            continue
        update = entity.trip_update
        route = update.trip.route_id
        route = route_prefix + route if route_prefix else FEED_ROUTE_NAMES.get(route, route)
        listed = update.stop_time_update
        stops = [] if update.trip.schedule_relationship in NOT_RUNNING else \
            [s for s in listed if s.schedule_relationship != STOP_SKIPPED]
        if not stops:
            if not route_prefix and (listed or update.trip.schedule_relationship in NOT_RUNNING):
                cancelled.append({"id": update.trip.trip_id, "route": route, "dir": _direction(update.trip.trip_id, listed),
                                  "origin": _origin_seconds(update.trip.trip_id), "date": update.trip.start_date})
            elif route_prefix and update.trip.trip_id and (listed or update.trip.schedule_relationship in NOT_RUNNING):
                # A railroad's trip ids are its static GTFS ids, so the planner finds the timetable copy by id (BUG-41).
                rail_cancelled.append({"id": update.trip.trip_id, "route": route, "date": update.trip.start_date})
            continue
        last_stop = stops[-1].stop_id[:-1] if stops[-1].stop_id[-1:] in (NORTH, SOUTH) else stops[-1].stop_id
        timeline = []
        for stop in stops:
            when = stop.arrival.time or stop.departure.time
            if not when:
                continue
            stop_id = stop.stop_id
            if route_prefix:
                direction = direction_between(route, station_prefix + stop_id, station_prefix + last_stop)
                if direction is None:
                    continue
                stop_id += direction
            index.setdefault(stop_id, []).append((when, route, last_stop))
            timeline.append((stop_id, int(stop.departure.time or when), int(stop.arrival.time or when)))
        if timeline and not route_prefix:
            trips.append({
                "id": update.trip.trip_id, "route": route, "dir": timeline[0][0][-1:],
                "origin": _origin_seconds(update.trip.trip_id), "date": update.trip.start_date,
                "stops": timeline, "last": last_stop,
            })
    return {"index": index, "trips": trips, "vehicles": vehicles, "cancelled": cancelled,
            "rail_cancelled": rail_cancelled, "timestamp": int(message.header.timestamp)}


STALE_SERVE_SECONDS = 120  # exclusive age limit for reads during refresh
_fetching = {}  # feed -> threading.Event while a download is running


def feed_data(feed, now=None):
    """The parsed feed. Fresh copies are shared: many requests at once cause one download,
    and a slightly old copy is served right away while a new one downloads in the background."""
    started = time.time() if now is None else now
    with _lock:
        cached = _cache.get(feed)
        age = started - cached[0] if cached else None
        if cached and age < FEED_TTL_SECONDS:
            return cached[1]
        running = _fetching.get(feed)
        if running is None:
            running = _fetching[feed] = threading.Event()
            starter = True
        else:
            starter = False
    if starter:
        if cached and age < STALE_SERVE_SECONDS:
            try:
                threading.Thread(target=_refresh, args=(feed, running), daemon=True).start()
            except RuntimeError:
                # No worker will signal waiters. Keep the snapshot age and allow a retry.
                with _lock:
                    if _fetching.get(feed) is running:
                        del _fetching[feed]
                running.set()
            return cached[1]
        _refresh(feed, running)
    elif cached and age < STALE_SERVE_SECONDS:
        return cached[1]
    else:
        running.wait(FEED_TIMEOUT_SECONDS + 2)
    with _lock:
        cached = _cache.get(feed)
    # A waiter can time out before the owner records a failure, or race a
    # successful replacement. Decide from the current snapshot in either case.
    checked = time.time() if now is None else now
    if cached is None or checked - cached[0] >= STALE_SERVE_SECONDS:
        raise OSError(f"feed {feed} unavailable")
    return cached[1]


_failed = {}  # feed -> when the last download failed


def refresh_in_background(feed, now=None):
    """Start downloading `feed` in a background thread when its copy is older than FEED_TTL_SECONDS (or missing) and
    no download is under way; never waits. For /api/health/, which must answer at once whatever the MTA's
    servers are doing (A2-18; it used to wait up to FEED_TIMEOUT_SECONDS for every feed). The download is
    reserved under the lock before the thread starts, so concurrent calls start one, and a thread that can't
    start gives the reservation back (Codex on #253). True if it started one."""
    started = time.time() if now is None else now
    with _lock:
        cached = _cache.get(feed)
        if (cached and started - cached[0] < FEED_TTL_SECONDS) or feed in _fetching:
            return False
        event = _fetching[feed] = threading.Event()
    try:
        threading.Thread(target=_refresh, args=(feed, event), name=f"feed-{feed}", daemon=True).start()
    except Exception:  # noqa: BLE001 - e.g. "can't start new thread": keep the old copy and its age, try next time
        with _lock:
            if _fetching.get(feed) is event:
                del _fetching[feed]
        event.set()  # nobody waits forever on a download that never began
        return False
    return True


def _refresh(feed, event):
    try:
        data = parse_feed_full(fetch_feed(feed), *RAIL_FEEDS.get(feed, ("", LIRR_STATION)))
        with _lock:
            checked = time.time()
            _cache[feed] = (checked, _newer(_cache.get(feed), data, checked))
    except (OSError, DecodeError, ValueError):
        _failed[feed] = time.time()
    finally:
        with _lock:
            _fetching.pop(feed, None)
        event.set()


def _newer(cached, data, now):
    """The snapshot to keep after a download (CX-18). The MTA's servers don't all answer with the same copy, so a
    download can be older, by the feed's own timestamp, than the one we hold. Keep the newer one, or trains would
    jump back to where they were and a departed train would reappear. Either way the download counts as a fresh
    check of the source (its fetch time is recorded), since nothing newer was there to be had.

    Only timestamps source_age accepts are compared (Codex on #327): a copy with no date, or stamped past the
    clock-skew allowance, never outranks a usable one, so a far-future download can't evict a good copy and a
    far-future copy held from earlier yields to the next usable download instead of blocking it until our clock
    catches up. When neither is usable, the download is kept."""
    held = (cached or (None, None))[1]
    if held is None or source_age(held, now) is None:
        return data
    if source_age(data, now) is None:
        return held
    return held if data["timestamp"] < held["timestamp"] else data


def source_age(data, now):
    """Seconds since the MTA made this snapshot, by its own timestamp, or None when that can't be known: the feed
    carries no timestamp, or one more than LIVE_CLOCK_SKEW_SECONDS ahead of our clock (CX-18). The download time
    never stands in for it: a feed fetched a second ago can hold predictions of any age (BUG-55). The same rule as
    the trip planner's feed_is_live, for the train map, line pages and /api/health/."""
    from .planner import LIVE_CLOCK_SKEW_SECONDS

    stamp = (data or {}).get("timestamp")
    if not stamp or now - stamp < -LIVE_CLOCK_SKEW_SECONDS:
        return None
    return max(0, now - stamp)


def feed_index(feed):
    """The station-board index of a feed (see feed_data)."""
    return feed_data(feed)["index"]


def feed_age(feed, now=None):
    """Seconds since the MTA produced the cached copy of this feed, or None: no copy yet, or one whose age can't
    be known (see source_age)."""
    cached = _cache.get(feed)
    if not cached:
        return None
    return source_age(cached[1], time.time() if now is None else now)


def _names(station_id=""):
    """Stop id -> name for the network a station belongs to. LIRR and Metro-North both number their
    stops 1, 2, 3..., so each railroad's names are looked up on their own."""
    stations = next((rail.values() for rail in (lirr_stations(), mnr_stations()) if station_id in rail), None)
    if stations is None:
        stations = catalog()["stations"]
    return {g: s["name"] for s in stations for g in s["gtfs_stop_ids"]}


def _reaches(datas, station, to):
    """{(route, stop id with direction, epoch): does that train stop at `to` later?} for the live
    subway trips at `station` (CL-44). A train that skips `to`, ends before it or runs to another
    branch is False; trains we have no stop list for (railroads) aren't in it, and trains that share
    a key but disagree are None (unknown, so not labelled)."""
    here = {stop + direction for stop in station["gtfs_stop_ids"] for direction in (NORTH, SOUTH)}
    there = set(to["gtfs_stop_ids"])
    found = {}
    for data in datas:
        for trip in data.get("trips") or ():
            stops = trip["stops"]
            for i, (stop_id, _, arrive) in enumerate(stops):
                if stop_id in here:
                    key = (trip["route"], stop_id, arrive)
                    reach = any(later[:-1] in there for later, _, _ in stops[i + 1:])
                    # The board's index has no trip id: two trains of a line at the same stop and second
                    # can't be told apart there. If they disagree, say nothing about either (None).
                    found[key] = reach if found.get(key, reach) == reach else None
    return found


def station_arrivals(station, now=None, to=None, lines=None):
    """{"N": [...], "S": [...]}: the next trains at a station, each {route, toward, minutes}.

    With `to` (the station the rider gets off at), each train we know the stops of also says
    `stops_at`: false when it won't stop there (skips it, turns short, or takes another branch).
    With `lines` (the ride's lines), only their trains are listed. Either way the PER_DIRECTION
    limit counts only trains that can make the ride, so the rider's train is never pushed off the
    list by other lines or by trains that skip their stop (CL-45)."""
    from .planner import feed_is_live

    feeds = sorted({FEED_FOR_ROUTE[r] for r in station["lines"] if r in FEED_FOR_ROUTE})
    with ThreadPoolExecutor(max_workers=max(1, len(feeds))) as pool:
        results = list(pool.map(_safe_feed, feeds))
    # Check the source timestamp on the same snapshot as its index, after all
    # downloads finish. A recent download can still contain old predictions.
    now = time.time() if now is None else now
    live = [data for data in results if feed_is_live(data, now)]
    indexes = [data["index"] for data in live]
    reaches = _reaches(live, station, to) if to else {}
    errors = len(feeds) - len(indexes)
    names = _names(station["id"])
    found = {NORTH: [], SOUTH: []}
    for index in indexes:
        for stop in station["gtfs_stop_ids"]:
            for direction in (NORTH, SOUTH):
                for when, route, last_stop in index.get(stop + direction, []):
                    minutes = (when - now) / 60
                    if lines and route not in lines:
                        continue
                    if -PAST_GRACE_SECONDS / 60 <= minutes <= LOOKAHEAD_MINUTES and last_stop != stop:
                        entry = {
                            "route": route,
                            "toward": names.get(last_stop, last_stop),
                            "minutes": max(0, round(minutes)),
                            "at": int(when),
                        }
                        reach = reaches.get((route, stop + direction, when))
                        if reach is not None:
                            entry["stops_at"] = reach
                        found[direction].append(entry)
    for direction in found:
        found[direction] = _first_that_count(sorted(found[direction], key=lambda a: a["at"]))
    return {"arrivals": found, "updated": int(now), "complete": errors == 0, "available": bool(indexes) or not feeds}


def _first_that_count(trains):
    """The next PER_DIRECTION trains that can make the ride, plus any that won't stop at the rider's stop
    before the last of them (kept, still marked stops_at: false, so the list stays in time order)."""
    kept, counted = [], 0
    for train in trains:
        if counted == PER_DIRECTION:
            break
        kept.append(train)
        counted += train.get("stops_at") is not False
    return kept


def _lines_param(raw):
    """?lines=E or ?lines=2,3 -> the set of line ids, or None (no filter) when absent or nothing usable."""
    wanted = {part.strip() for part in (raw or "").split(",")[:MAX_LINES_PARAM]}
    wanted = {line for line in wanted if LINE_ID.match(line)}
    return wanted or None


def _safe_feed(feed):
    try:
        return feed_data(feed)
    except (OSError, DecodeError, ValueError):
        return None


@require_GET
def arrivals_api(request):
    """GET /api/arrivals/?station=ID[&to=ID][&lines=A,C] -> next trains each way, from the live feeds."""
    station = find_station(request.GET.get("station", ""))
    if station is None:
        return JsonResponse({"error": "Unknown station."}, status=404)
    # The rider's stop (CL-44): trains that won't stop there say so. An unknown id is ignored.
    to = find_station(request.GET.get("to", "")) if request.GET.get("to") else None
    # The ride's lines (CL-45): other lines' trains can't push the rider's off the list.
    data = station_arrivals(station, to=to, lines=_lines_param(request.GET.get("lines")))
    data["station"] = {"id": station["id"], "name": station["name"]}
    response = JsonResponse(data)
    response["Cache-Control"] = "no-store"
    return response
