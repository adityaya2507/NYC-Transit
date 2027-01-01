"""Trip options from the real timetable, with live trains where the feeds have them.

`plan_timed` answers the same question as transit.plan_trip (and returns the same shape,
so the pages don't care which one ran), but every leg has real clock times: when the
train leaves, when you get off, how long you wait between trains. Live predictions
replace the schedule for trains the MTA is tracking; everything else is the schedule,
and each ride says which one it is.
"""
import bisect
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta

from . import accessibility
from . import airtrain
from . import buses as bus
from . import fares
from . import lirr as lirr_timetable
from . import mnr as mnr_timetable
from . import ferry
from . import landmass
from . import nycferry
from . import shuttles as shuttle_buses
from . import router, timetable
from . import transit as tr
from .schedule import _day as service_date

LIVE_WINDOW_SECONDS = 90 * 60  # live trains matter for trips starting within this
LIVE_MAX_AGE_SECONDS = 5 * 60  # older feeds are ignored (and the trip says "scheduled")
LIVE_CLOCK_SKEW_SECONDS = 60  # a feed may be stamped this far ahead of our clock; further ahead isn't trusted
SIMILAR_SLACK_SECONDS = 120  # an extra change has to save more than this to be worth showing
MAX_SLACK_SECONDS = 15 * 60
MAX_SLACK_SHARE = 0.5
VARIETY_SLACK_SECONDS = 30 * 60
# The cheapest fare is offered when it's this much slower at most (CL-87): one Staten Island Ferry later (every 30 min),
# and then some. LaGuardia -> St George: the $6 Q72 > 7 > 5 makes an earlier boat than the $3 M60 > W.
CHEAPER_FARE_SLACK_SECONDS = 45 * 60
EXTRA_SEARCH_BUDGET_SECONDS = 4.0  # optional searches stop after this (Render's free plan has 0.1 CPU)  # a different kind of trip (no LIRR, subway only, by bus) may be this much slower
REGULAR_ALTERNATIVES_AFTER = 1  # CL-87: searches run before the regular-fare alternatives (skipping the fastest trip's first line)
ARRIVE_BY_WINDOW_SECONDS = 3 * 3600  # look for a trip leaving up to this long before the deadline...
ARRIVE_BY_WIDE_WINDOW_SECONDS = 6 * 3600  # ...and this long if there's none (Staten Island overnight)
ARRIVE_BY_RETRIES = 3  # an alternative that gets there late is searched again, leaving earlier
ARRIVE_BY_STEPS = 9  # binary search: 3 h down to ~20 s
ARRIVE_BY_FEWER_RIDES_SECONDS = MAX_SLACK_SECONDS  # BUG-107: look this far before the latest departure for fewer changes
ARRIVE_BY_FEWER_RIDES_STEP_SECONDS = 5 * 60  # ... stepping back at least this much a search (a late last train can't be caught up)
NEAREST_ONLY_EXTRA_SECONDS = 180  # "least walking": only stations within 3 min of the closest
FAR_WALK_SECONDS = 10 * 60  # an end this far from the subway: wait for the bus schedule to load
BUS_LOAD_WAIT_SECONDS = 25
MAX_BUS_PATTERNS_PER_END = 140  # bus patterns running near each end (a pattern is one route, one time band)
EXPRESS_VARIETY_SLACK_SECONDS = 60 * 60  # how much slower the regular-fare choice beside an express bus may be
MAX_EXPRESS_PATTERNS_PER_END = 24  # express buses (BM, BxM, QM, SIM, X) get their own share, so they never crowd out local ones
BUS_WINDOW_BEFORE_SECONDS = 30 * 60
BUS_FALLBACK_METRES = 4000
END_STOPS_METRES = 900  # bus stops this close to a trip's start or end are worth a look (CL-73; was 650 m)
END_STOPS = 36  # at most this many of them: every route's nearest, then the nearest others (CL-73; was 12)
BUS_FALLBACK_STOPS = 6
BUS_WINDOW_AFTER_SECONDS = 3 * 3600
MAX_BUS_PATTERNS = 160  # per trip: the bus lines near its start and end
NEARBY_START_WALK_SECONDS = 8 * 60  # from a station: other lines this close on foot count as alternatives (Clark St -> High St)
# A trip from the station next door (BUG-101, CL-79) is shown beside the rider's own station's trips when it gets there
# at least this much sooner, walk included (34 St-Penn Station -> Parkside Av: the Q from 34 St-Herald Sq) ...
NEXT_DOOR_MIN_SAVING_SECONDS = 5 * 60
# ... or with fewer rides, no later than the quickest from the rider's station plus SIMILAR_SLACK_SECONDS a ride saved
# (Junius St -> Broadway Junction: the L from Livonia Av for one fare, not the 3 one stop and a walk back for two).
NO_SIBLING_MODES = ("bus", "ferry", "lirr", "shuttle")  # modes whose "same ride" lines aren't looked up (see _same_ride_lines)
RAIL_MODES = ("lirr", "mnr")  # railroads: own ticket and timetable, offered unasked only when clearly quicker
OWN_TICKET_MODES = RAIL_MODES + ("nycferry",)  # never let these push out a trip on OMNY alone
SHUTTLE_STOP = shuttle_buses.SHUTTLE_STOP  # a change from a train to a replacement shuttle bus (CL-38)
FROM_SHUTTLE = shuttle_buses.FROM_SHUTTLE  # and from the shuttle bus back to a train
# CL-84 (BUG-108): a shuttle bus adds two rides (the bus, then the train again), so while shuttles run the search
# may take this many more rides, rather than finding nothing and falling back to the suspended line.
SHUTTLE_EXTRA_ROUNDS = 2
LIRR_MIN_SAVING_SECONDS = 10 * 60  # the LIRR needs its own ticket: offered unasked only if it saves this much
# NYC Ferry (IN-06 stage 2): its own $-ticket and published (not live) timetable, so like the railroads it is
# offered unasked only when clearly quicker, or when the rider asks for it (modes=...,nycferry).
FERRY_MODE = "nycferry"
FERRY_MIN_SAVING_SECONDS = 10 * 60
FERRY_NEAR_END_METRES = 1000  # landings this close to a trip's start or end are worth a look
FERRY_TO_SUBWAY_METRES = 800  # a landing this close to a subway station is a transfer (landings sit at the water's edge)

# An express bus costs $7.25 against $3.00 (review of #50): it leads the list only when it beats the best
# regular-fare trip by this much, and each extra express boarding (another $7.25) must save this much too.
EXPRESS_MIN_SAVING_SECONDS = 10 * 60
# A street walk between two stations means paying $3.00 again (CL-49): such a trip never pushes out one that
# stays inside the gates, and it's shown first only when it saves at least this much over the best of those.
# The same holds for any trip whose regular fare is higher, such as a second bus-subway transfer (CL-82).
SECOND_FARE_MIN_SAVING_SECONDS = 5 * 60
UNPRICED_FARE_FLAGS = ("lirr_unpriced", "mnr_unpriced", "nycferry_unpriced")  # fare parts the app can't price


def feed_is_live(data, now):
    """True when a live feed's own timestamp says it's current: dated, at most LIVE_MAX_AGE_SECONDS old and
    at most LIVE_CLOCK_SKEW_SECONDS ahead of `now` (CL-26). The download time doesn't count: a feed we just
    fetched can still hold old predictions, and one with no date has predictions of unknown age."""
    stamp = (data or {}).get("timestamp")
    return bool(stamp) and -LIVE_CLOCK_SKEW_SECONDS <= now - stamp <= LIVE_MAX_AGE_SECONDS


def _live_trips(day, now):
    """(live trips for router, {(route, dir): cutoff seconds}, {(route, dir): cancelled start seconds},
    feeds used, feeds missing)."""
    from .arrivals import FEEDS, RAIL_FEEDS, feed_data

    # Railroad feeds (LIRR, Metro-North) never yield subway trips or cancellations, so they're not
    # fetched here and a railroad feed being down doesn't count as missing live subway data.
    feeds = [f for f in FEEDS if f not in RAIL_FEEDS]
    by_gtfs = {g: s["id"] for s in tr.catalog()["stations"] for g in s["gtfs_stop_ids"]}
    midnight = timetable.midnight_epoch(day)
    trips, cutoff, cancelled, used, missing = [], {}, {}, [], []

    def day_offset(stamp):
        """Seconds from `day`'s clock to that of the trip's own service day ("20261223"): last night's
        trains count from a day earlier, those after midnight tonight from a day later."""
        own = service_date(stamp)
        return timetable.midnight_epoch(own) - midnight if own else 0


    def get(feed):
        try:
            return feed, feed_data(feed)
        except Exception:
            return feed, None

    with ThreadPoolExecutor(max_workers=len(feeds)) as pool:
        results = list(pool.map(get, feeds))
    for feed, data in results:
        if not feed_is_live(data, now):
            missing.append(feed)
            continue
        used.append(feed)
        for trip in data["trips"]:
            stops, times = [], []
            for stop_id, departs, _arrives in trip["stops"]:
                sid = by_gtfs.get(stop_id.rstrip("NS"))
                if sid is None or (stops and stops[-1] == sid):
                    continue
                t = departs - midnight
                if times and t < times[-1]:
                    t = times[-1]
                stops.append(sid)
                times.append(t)
            route = timetable.ROUTE_NAMES.get(trip["route"], trip["route"])
            if len(stops) >= 2:
                trips.append({"route": route, "dir": trip["dir"], "stops": stops, "times": times,
                              "headsign": tr.station_name(by_gtfs.get(trip["last"], trip["last"]))})
            origin = trip.get("origin")
            if origin is not None:
                origin += day_offset(trip.get("date"))
                key = (route, trip["dir"])
                cutoff[key] = max(cutoff.get(key, -timetable.DAY_SECONDS), origin + 1)
        for trip in data.get("cancelled", ()):  # their timetable copy must not be offered either (BUG-38)
            if trip["origin"] is not None and trip["dir"]:
                route = timetable.ROUTE_NAMES.get(trip["route"], trip["route"])
                cancelled.setdefault((route, trip["dir"]), set()).add(trip["origin"] + day_offset(trip["date"]))
    return trips, cutoff, cancelled, used, missing


def _rail_cancellations(now):
    """({railroad feed: [{"id", "route", "date"}] cancelled trains}, feeds that couldn't be read fresh), for
    the railroads whose timetable is loaded (BUG-41). Fetched apart from the subway feeds: a railroad feed
    being down must never count as missing live subway data."""
    from .arrivals import LIRR_FEED, MNR_FEED, feed_data

    feeds = [feed for feed, source in ((LIRR_FEED, lirr_timetable), (MNR_FEED, mnr_timetable)) if source.current() is not None]
    found, missing = {}, []
    for feed in feeds:
        try:
            data = feed_data(feed)
        except Exception:  # noqa: BLE001 (an unreadable feed only means no cancellations are known)
            data = None
        if not feed_is_live(data, now):
            missing.append(feed)
            continue
        found[feed] = data.get("rail_cancelled", [])
    return found, missing


def _cancelled_starts(table, day, cancelled):
    """{pattern index: [start seconds on `day`'s clock]} of the railroad trains in `cancelled` (live
    feed entries, matched by GTFS trip id). Nothing when the timetable is standing in for a day it doesn't
    cover: its trains are then another day's, and their ids aren't the ones running."""
    drop = {}
    if not cancelled or lirr_timetable.reference_day(table, day) != day:
        return drop
    by_id = table.trip_starts()
    midnight = timetable.midnight_epoch(day)
    for trip in cancelled:
        hit = by_id.get(trip.get("id"))
        if hit is None:
            continue
        index, start, service = hit
        own = service_date(trip.get("date")) or day
        if not table.runs(service, own):
            continue
        drop.setdefault(index, []).append(start + timetable.midnight_epoch(own) - midnight)
    return drop


def _blocked_stations(depart=None):
    """(stations whose accessible elevator is out for a trip leaving at `depart`, whether the
    outage list was fresh and complete). See accessibility.status."""
    found = accessibility.status(depart)
    return found.blocked, found.known


class Context:
    """Everything one planning request needs, built once."""

    def __init__(self, table, moment, live=True, live_at=None):
        self.day, self.seconds = timetable.service_day(moment)
        self.midnight = timetable.midnight_epoch(self.day)
        now = time.time()
        self.live_used, self.live_missing = [], []
        trips, cutoff, cancelled, rail_cancelled = [], {}, {}, {}
        self.rail_live_missing = []
        if live and abs((live_at or moment).timestamp() - now) < LIVE_WINDOW_SECONDS:
            from .arrivals import LIRR_FEED, MNR_FEED

            with ThreadPoolExecutor(max_workers=1) as pool:  # the railroad feeds download beside the subway's
                rail = pool.submit(_rail_cancellations, now)
                trips, cutoff, cancelled, self.live_used, self.live_missing = _live_trips(self.day, now)
                found, self.rail_live_missing = rail.result()
            rail_cancelled = {"lirr": found.get(LIRR_FEED), "mnr": found.get(MNR_FEED)}
        self.routes = router.build_routes(table, self.day, trips, cutoff, cancelled)
        self.routes += _lirr_routes(self.day, cancelled=rail_cancelled.get("lirr"))
        # Metro-North, same format (CL-09 stage 2)
        self.routes += _lirr_routes(self.day, mnr_timetable, "mnr", cancelled=rail_cancelled.get("mnr"))
        self.routes += ferry.routes(self.day)  # free, 24/7, published (not live) times
        self.serving = router.index_routes(self.routes)
        self.walks = tr._graph()[2]

    def epoch(self, seconds):
        return int(self.midnight + seconds)


def _lirr_routes(day, source=lirr_timetable, mode="lirr", cancelled=None):
    """The day's railroad trains (LIRR, or Metro-North with source=mnr) as router routes (none until
    that timetable has loaded). `cancelled`: that railroad's live-feed cancellations, left out (BUG-41)."""
    table = source.current()
    if table is None:
        return []
    drop = _cancelled_starts(table, day, cancelled)
    out = []
    for i, (pattern, starts) in enumerate(zip(table.patterns, table.starts_for(lirr_timetable.reference_day(table, day)))):
        if i in drop:
            starts = list(starts)  # starts_for's lists are shared between requests: never change them
            for start in drop[i]:
                if start in starts:
                    starts.remove(start)
        if not starts:
            continue
        if "_ndir" not in pattern:  # the station data's direction (N = towards the end of its stop list)
            pattern["_ndir"] = tr.direction_between(pattern["route"], pattern["stops"][0], pattern["stops"][-1]) or ""
        out.append(router.Route(pattern["route"], pattern["_ndir"], pattern["stops"], pattern["offsets"], starts,
                                pattern.get("headsign", ""), index=pattern["index"], mode=mode))
    return out


CONTEXT_TTL_SECONDS = 30  # same as the live feeds: rebuilding the trains list more often gains nothing
_contexts = {}


def _context(table, moment, live, live_at=None):
    """Context objects are shared between requests for the same day for up to 30 s."""
    use_live = live and abs((live_at or moment).timestamp() - time.time()) < LIVE_WINDOW_SECONDS
    key = (id(table), timetable.service_day(moment)[0], use_live)
    cached = _contexts.get(key)
    if cached and time.time() - cached[0] < CONTEXT_TTL_SECONDS:
        return cached[1]
    ctx = Context(table, moment, live=live, live_at=live_at)
    if len(_contexts) > 8:
        _contexts.clear()
    _contexts[key] = (time.time(), ctx)
    return ctx


# ---------- buses ----------

_station_grid = {}


def _stations_near(point, metres):
    """[(station id, metres)] for subway stations (not LIRR) within `metres` of point."""
    if not _station_grid:
        lirr = tr.rail_stations()
        for s in tr.catalog()["stations"]:
            if "lat" in s and s["id"] not in lirr:
                _station_grid.setdefault((int(s["lat"] / bus.GRID), int(s["lon"] / bus.GRID)), []).append(s)
    ci, cj = int(point[0] / bus.GRID), int(point[1] / bus.GRID)
    out = []
    for di in (-1, 0, 1):
        for dj in (-1, 0, 1):
            for s in _station_grid.get((ci + di, cj + dj), ()):
                d = bus._metres(point, (s["lat"], s["lon"]))
                if d <= metres and landmass.walkable(point, (s["lat"], s["lon"])):
                    out.append((s["id"], d))
    return out


def _walk_minutes_m(metres):
    return max(1.0, round(metres / bus.WALK_M_PER_MIN, 1))


def _end_stops(schedule, found):
    """The bus stops worth a look at one end of a trip, from found = [(metres, stop)] nearest first (CL-73): the
    nearest stop of every route and direction, then the nearest others, END_STOPS in all. By distance alone, 12 stops
    of one busy corner could crowd out a quicker route a block further on: at 96 of 110 places the bus serves, more
    than 12 stops are within 650 m (docs/cl73-bus-stops)."""
    keep, seen = [], set()
    for f in found:
        lines = {(schedule.patterns[pi].route, schedule.patterns[pi].dir) for pi in schedule.at_stop.get(f[1], ())}
        if lines - seen:
            keep.append(f)
            seen |= lines
    chosen = set(keep)
    keep += [f for f in found if f not in chosen][:max(0, END_STOPS - len(keep))]
    return sorted(keep)[:END_STOPS]


def _bus_extras(ctx, location, goal_point, far, at_seconds=None):
    """Bus lines that stop near the trip's start or end, ready for the router:
    (routes, start nodes, goal nodes, extra walks {node: [(other, minutes, "bus")]})."""
    if location is None and goal_point is None:
        return None
    schedule = bus.current(wait_seconds=BUS_LOAD_WAIT_SECONDS if far else 0)
    if schedule is None:
        return None
    def near_end(point):
        # No stop within a short walk (the far end of the Rockaways, say): look further out.
        # Only stops on the same land: no walk across the Hudson to a Battery Park City bus (A2-19).
        if point is None:
            return []

        def on_land(metres):
            return landmass.nearest_shore(point, schedule.near(point, metres), lambda f: schedule.stops[f[1]][1:3])
        return _end_stops(schedule, on_land(END_STOPS_METRES)) or on_land(BUS_FALLBACK_METRES)[:BUS_FALLBACK_STOPS]

    # At the JFK terminals, only a stop along that terminal's own frontage, never the cargo area's (CL-70)
    stop_at = lambda found: schedule.stops[found[1]][1:3]
    near_start = airtrain.walkable_stops(location, near_end(location), stop_at)
    near_goal = airtrain.walkable_stops(goal_point, near_end(goal_point), stop_at)
    # A route is split into many patterns by time of day, so keep only patterns with a trip around
    # the time of travel, and give the start and the end a fair share each (a busy hub at one end
    # mustn't crowd out the only buses at the other).
    lo = (at_seconds - BUS_WINDOW_BEFORE_SECONDS) if at_seconds is not None else None
    hi = (at_seconds + BUS_WINDOW_AFTER_SECONDS) if at_seconds is not None else None

    def running(pi):
        starts = schedule.starts(pi, ctx.day)
        if not starts or lo is None:
            return bool(starts)
        run = schedule.patterns[pi].offsets[-1]
        i = bisect.bisect_left(starts, lo - run)
        return i < len(starts) and starts[i] <= hi

    def pick(near_list, express=False, limit=MAX_BUS_PATTERNS_PER_END):
        out = []
        for _, sid in sorted(near_list):
            for pi in schedule.at_stop.get(sid, ()):
                if pi not in out and bus.is_express(schedule.patterns[pi].route) == express and running(pi):
                    out.append(pi)
                    if len(out) >= limit:
                        return out
        return out

    def pick_all(near_list):
        return pick(near_list) + pick(near_list, express=True, limit=MAX_EXPRESS_PATTERNS_PER_END)

    chosen = list(dict.fromkeys(pick_all(near_start) + pick_all(near_goal)))
    routes = []
    for pi in chosen:
        starts = schedule.starts(pi, ctx.day)
        p = schedule.patterns[pi]
        r = router.Route(p.route, p.dir, [bus.node(x) for x in p.stops], p.offsets, starts, p.headsign, mode="bus",
                         no_pickup=p.no_pickup, no_dropoff=p.no_dropoff)
        r.pattern = p
        routes.append(r)
    if not routes:
        return None
    walks = {}
    used = {x for r in routes for x in r.stops}
    for n in used:
        name, lat, lon = schedule.stops[n[len(bus.NODE_PREFIX):]]
        for station, d in _stations_near((lat, lon), bus.TO_SUBWAY_METRES):
            m = _walk_minutes_m(d)
            walks.setdefault(n, []).append((station, m, "bus"))
            walks.setdefault(station, []).append((n, m, "bus"))
        for d, other in schedule.near((lat, lon), bus.BUS_TO_BUS_METRES):
            o = bus.node(other)
            if o != n and o in used:
                walks.setdefault(n, []).append((o, _walk_minutes_m(d), "bus"))
    starts = [(bus.node(sid), _walk_minutes_m(d) * 60) for d, sid in near_start]
    goals = {bus.node(sid): _walk_minutes_m(d) * 60 for d, sid in near_goal}
    return routes, starts, goals, walks


def _is_landing(n):
    """An NYC Ferry landing node ("NF<stop id>"): not a subway station (like a bus stop node)."""
    return isinstance(n, str) and n.startswith(nycferry.STATION_PREFIX) and n in nycferry.network()["stations"]


def _off_network(n):
    """A bus stop or ferry landing: walked to on the street, never a station page."""
    return bus.is_node(n) or _is_landing(n)


_ferry_days = {}


def _ferry_network(day):
    """(routes, walks) for NYC Ferry on `day`, or None. Only from a timetable that covers that very day:
    an out-of-date ferry schedule is never shown (unlike the railroads' nearest-weekday fallback)."""
    table = nycferry.current()
    if table is None or not table.covers(day):
        return None
    key = (id(table), day)
    if key in _ferry_days:
        return _ferry_days[key]
    routes = []
    for pattern, starts in zip(table.patterns, table.starts_for(day)):
        if starts:
            routes.append(router.Route(pattern["route"], pattern["dir"], pattern["stops"], pattern["offsets"], starts,
                                       pattern.get("headsign", ""), index=pattern["index"], mode=FERRY_MODE))
    landings = nycferry.network()["stations"]
    walks = {}
    for sid, landing in landings.items():
        for station, d in _stations_near((landing["lat"], landing["lon"]), FERRY_TO_SUBWAY_METRES):
            m = _walk_minutes_m(d)
            walks.setdefault(sid, []).append((station, m, "ferry"))
            walks.setdefault(station, []).append((sid, m, "ferry"))
    if len(_ferry_days) > 4:
        _ferry_days.clear()
    _ferry_days[key] = (routes, walks) if routes else None
    return _ferry_days[key]


def _ferry_extras(ctx, location, goal_point):
    """NYC Ferry for one trip, in the shape of _bus_extras: (routes, start nodes, goal nodes, walks)."""
    found = _ferry_network(ctx.day)
    if found is None:
        return None
    routes, walks = found
    landings = nycferry.network()["stations"]

    def near(point):
        if point is None:
            return []
        out = [(bus._metres(point, (l["lat"], l["lon"])), sid) for sid, l in landings.items()
               if landmass.walkable(point, (l["lat"], l["lon"]))]  # A2-19
        return sorted((d, sid) for d, sid in out if d <= FERRY_NEAR_END_METRES)

    starts = [(sid, _walk_minutes_m(d) * 60) for d, sid in near(location)]
    goals = {sid: _walk_minutes_m(d) * 60 for d, sid in near(goal_point)}
    return routes, starts, goals, walks


def _combine(*extras):
    """Several extras (buses, ferries) as one."""
    extras = [e for e in extras if e]
    if not extras:
        return None
    routes, starts, goals, walks = [], [], {}, {}
    for r, st, g, w in extras:
        routes += r
        starts += st
        goals.update({k: v for k, v in g.items() if k not in goals})
        for sid, extra in w.items():
            walks[sid] = walks.get(sid, []) + extra
    return routes, starts, goals, walks


def _with_passages(walks, passages):
    """walks plus the free passages the MTA's files don't list (tr.extra_passages, CL-62), inside the fare gates.
    A passage replaces the street walk between the same two stations. The shared lists are never changed."""
    if not passages:
        return walks
    walks = dict(walks)
    for p in passages:
        walks[p.a] = [w for w in walks.get(p.a, ()) if w[0] != p.b] + [(p.b, p.minutes, True)]
    return walks


def _through_passage(journey, passages, closed_only=False):
    """True if the journey walks along one of these passages (closed_only: while it's closed, at either end of the
    walk: a rider who goes in at 23:52 and would come out at 00:00:30 meets a locked gate, Account 3 on #179).
    Coming out exactly at closing time counts as closed (open_at(24:00) is False), the safe side."""
    hours = {(p.a, p.b): p for p in passages}

    def closed(part):
        p = hours[(part[1], part[2])]
        return not (p.open_at(part[3]) and p.open_at(part[4]))
    return any(part[0] == "walk" and (part[1], part[2]) in hours and (not closed_only or closed(part))
               for part in journey["parts"])


def _through_closed_passage(journey, passages):
    return _through_passage(journey, passages, closed_only=True)


def _merge_network(ctx, extras):
    """The day's subway network plus this trip's buses and ferries (the shared parts are never changed)."""
    if not extras:
        return ctx.routes, ctx.serving, ctx.walks
    routes = ctx.routes + extras[0]
    serving = dict(ctx.serving)
    base = len(ctx.routes)
    for ri, r in enumerate(extras[0], start=base):
        for i, sid in enumerate(r.stops):
            serving[sid] = serving.get(sid, []) + [(ri, i)]
    walks = dict(ctx.walks)
    for sid, extra in extras[3].items():
        walks[sid] = list(walks.get(sid, ())) + extra
    return routes, serving, walks


def _with_routes(routes, serving, more):
    """The network plus `more` routes, leaving the shared lists untouched."""
    if not more:
        return routes, serving
    serving = dict(serving)
    for ri, r in enumerate(more, start=len(routes)):
        for i, sid in enumerate(r.stops):
            serving[sid] = serving.get(sid, []) + [(ri, i)]
    return routes + more, serving


def _place(n):
    if _is_landing(n):
        landing = nycferry.network()["stations"][n]
        return {"id": None, "name": landing["name"], "lat": landing["lat"], "lon": landing["lon"], "landing": n,
                "accessible": bool(landing.get("accessible"))}
    if bus.is_node(n):
        schedule = bus.current()
        return schedule.place(n[len(bus.NODE_PREFIX):]) if schedule else {"id": None, "name": ""}
    return tr._place(n)


def _name(n):
    return _place(n)["name"] if _off_network(n) else tr.station_name(n)


def _bus_ride_leg(r, i, k):
    """A bus ride in the same shape as a subway ride leg."""
    schedule = bus.current()
    stops = []
    for x in range(i, k + 1):
        place = _place(r.stops[x])
        stops.append({"id": None, "name": place["name"], "lat": place["lat"], "lon": place["lon"],
                      "min": round((r.offsets[x] - r.offsets[i]) / 60, 1)})
    info = (schedule.routes.get(r.route) if schedule else None) or {}
    heading = schedule.side(r.pattern, i) if schedule and hasattr(r, "pattern") else ""
    return {
        "kind": "ride", "mode": "bus", "route": r.route, "also": [], "direction": r.direction,
        "toward": [bus._title(r.headsign) if r.headsign.isupper() or " via " in r.headsign else r.headsign],
        "from": _place(r.stops[i]), "to": _place(r.stops[k]),
        "stops": stops, "minutes": round((r.offsets[k] - r.offsets[i]) / 60, 1),
        "shape": [[s["lat"], s["lon"]] for s in stops], "color": info.get("color") or bus.BUS_BLUE,
        "route_name": info.get("name", ""), "heading": heading,
    }


def plan_timed(goal=None, start=None, location=None, prefer=None, step_free=False, goal_point=None,
               start_name=None, goal_name=None, exclude=(), problems=None, depart=None, arrive_by=None,
               table=None, live=True, modes=None, avoid=(), max_walk_m=None, arrive_window=ARRIVE_BY_WINDOW_SECONDS,
               suspensions=None):
    """Like transit.plan_trip, with real times. depart / arrive_by are datetimes (default: now).

    `avoid`: kinds of transport not to use ("bus", "rail" = LIRR, "ferry"). `max_walk_m`: walk at most
    this far to the first stop and from the last one, when any stop is that close (see transit.walk_limit).
    Every option of an `arrive_by` trip gets there on time and leaves in the future. If the deadline can't
    be met any more, the answer has `arrive_by_missed` and the soonest trips instead. `arrive_window` is
    how long before the deadline to look for a departure. `suspensions` (planned.suspensions_at): lines and
    stations with no trains at the trip's time; used only when nothing else gets there (CL-28).
    """
    avoid = set(avoid or ())
    table = table or timetable.current()
    if table is None:
        return None
    stations = tr._stations()
    problems = problems or {}
    if (goal is None and goal_point is None) or (start is None and location is None):
        return None
    if (goal is not None and goal not in stations) or (start is not None and start not in stations):
        return None
    if start is not None and goal is not None and (start == goal or goal in tr._siblings(start)):
        return {"options": [], "timed": True, "same_place": True}
    if tr.same_spot(location if start is None else None, goal_point if goal is None else None):
        return {"options": [], "timed": True, "same_place": True}  # no ride needed: the page offers the walk
    blocked, elevators_known = _blocked_stations(arrive_by or depart) if step_free else (set(), True)
    # The timetable has no LIRR: from or to a place, start and end at subway stations only
    # (an LIRR station there only adds a pointless walk via the LIRR terminal).
    # "LIRR" below means the railroads: the LIRR and Metro-North (same ticket rules, same treatment).
    lirr_end = any(sid in tr.rail_stations() for sid in (start, goal) if sid)
    rail_ok = "rail" not in avoid or lirr_end  # going to a railroad station means riding the railroad
    lirr_requested = bool(modes) and tr.LIRR in modes and rail_ok
    lirr_ready = rail_ok and (lirr_timetable.current() is not None or mnr_timetable.current() is not None)
    # From or to a place: the nearest subway stations, plus (once the LIRR timetable is in) the
    # nearest LIRR stations too. Picked separately, so LIRR stations never crowd out the subway.
    lirr = tr.rail_stations()
    subway_only = set(tr._stations()) - set(lirr)

    def near(station_id, point):
        found = tr.access_points(station_id, point, step_free, skip=lirr, blocked=blocked)  # CL-70: JFK by AirTrain
        if station_id is None and lirr_ready:
            found += tr.access_points(None, point, step_free, skip=subway_only, blocked=blocked)
        return found

    starts = [(sid, m * 60) for sid, m in near(start, location) if start is not None or lirr_ready or sid not in lirr]
    if step_free and start is not None:  # also skip platforms whose elevator is out right now
        keep = set(tr.step_free_ends([sid for sid, _ in starts], blocked))
        starts = [(sid, w) for sid, w in starts if sid in keep]
    if start is not None:  # CL-71: and the complex's differently-named members, through the passage inside
        starts += _passage_starts(starts, tr._graph()[2], step_free, blocked)
    if goal is not None:
        goals = {sid: 0 for sid in (tr.step_free_ends(tr._siblings(goal), blocked) if step_free else tr._siblings(goal))}
        end_label = None
    else:
        goals = {sid: m * 60 for sid, m in near(None, goal_point)}
        end_label = tr._point_label(goal_point, goal_name)
    start_label = {"id": start, "name": stations[start]["name"]} if start else tr._point_label(location, start_name)
    rail_station = lambda sid: sid in lirr
    starts = tr.walk_limit(starts, max_walk_m, seconds=True, group=rail_station)
    goals = dict(tr.walk_limit(list(goals.items()), max_walk_m, seconds=True, group=rail_station))
    # No station on foot at one end (Rikers Island, Bayonne, Governors Island: A2-19) isn't "no route" yet: a bus or
    # ferry there may still go (the Q100, the S89, NYC Ferry). That's decided once their stops are added below.
    no_station_start, no_station_goal = not starts, not goals

    excluded = {r.upper() for r in exclude} | ({ferry.ROUTE} if "ferry" in avoid else set())
    closed = {r for r, status in problems.items() if status in tr.CLOSED_STATUSES}
    suspensions = suspensions or {}
    closed |= set(suspensions.get("lines") or ())
    segments = {r: frozenset(s) for r, s in (suspensions.get("segments") or {}).items() if s}
    disrupted = {r for r, status in problems.items() if status not in tr.GOOD_STATUSES}
    ends = {sid for sid, _ in starts} | set(goals)  # your own start and end are always allowed (with a warning)
    boardable = (lambda sid: sid in ends or (tr.is_step_free(sid) and sid not in blocked)) if step_free else None

    ferry_requested = bool(modes) and FERRY_MODE in modes

    def allowed(skip=(), with_lirr=lirr_requested and lirr_ready, with_ferry=None):
        ferry_ok = ferry_requested if with_ferry is None else with_ferry
        return lambda route: (with_lirr or not tr.is_rail(route)) and (ferry_ok or not nycferry.is_route(route)) \
            and route not in excluded and route not in closed and route not in skip

    moment = (arrive_by or depart or datetime.now(timetable.NEW_YORK))
    if arrive_by is not None:
        # The day the earliest departure belongs to: its trains go on past midnight, but it has none from before.
        moment = arrive_by - timedelta(seconds=arrive_window)
    if not table.covers(timetable.service_day(moment)[0]):
        return None  # the timetable doesn't reach this date: fall back to typical times
    live_at = arrive_by - timedelta(seconds=ARRIVE_BY_WINDOW_SECONDS // 2) if arrive_by is not None else None
    ctx = _context(table, moment, live, live_at)
    # Buses near the start or end (an address far from the subway may only be reachable by bus).
    far = (location is not None and (no_station_start or min(w for _, w in starts) > FAR_WALK_SECONDS)) or \
          (goal_point is not None and (no_station_goal or min(goals.values()) > FAR_WALK_SECONDS))
    bus_extras = None if "bus" in avoid else _bus_extras(
        ctx, location if start is None else None, goal_point if goal is None else None, far,
        at_seconds=timetable.service_day(moment)[1])
    ferry_extras = None if "ferry" in avoid else _ferry_extras(
        ctx, location if start is None else None, goal_point if goal is None else None)
    ferry_ready = ferry_extras is not None
    extras = _combine(bus_extras, ferry_extras)
    routes_all, serving_all, walks_all = _merge_network(ctx, extras)
    # CL-38: free shuttle buses across a suspended stretch, when its alert says they run
    shuttle_routes = shuttle_buses.shuttle_routes(table, suspensions.get("shuttles"))
    routes_all, serving_all = _with_routes(routes_all, serving_all, shuttle_routes)
    rounds = router.MAX_ROUNDS + (SHUTTLE_EXTRA_ROUNDS if shuttle_routes else 0)
    if extras:
        starts = starts + tr.walk_limit(extras[1], max_walk_m, seconds=True)
        goals = {**goals, **{n: w for n, w in tr.walk_limit(list(extras[2].items()), max_walk_m, seconds=True) if n not in goals}}
        if boardable is not None:
            old_boardable = boardable
            # The last check's own rule (every MTA bus kneels and has a ramp; a landing is step-free when the feed
            # says so and isn't blocked today), so the search never finds a trip that check would drop (BUG-79)
            boardable = lambda sid: accessibility.usable(sid, blocked) or old_boardable(sid)
    if boardable is not None:
        boardable = _remembered(boardable)
    if not starts or not goals:
        return {"options": []}  # nothing to board within a walk of one end, by any mode

    def change(sid, same_direction):
        return _change_seconds(sid, same_direction, step_free)

    passages = [p for p in tr.extra_passages() if p.step_free or not step_free]  # step-free: only step-free ones
    walks_open = _with_passages(walks_all, passages)

    # CL-78: the base search below asks again for the departure the deadline search settled on. Within this
    # request, same departure, same options object and same starts: the answer is the one already found.
    reuse = {}

    def run(at_seconds, options, starts_=starts):
        key = (at_seconds, id(options), id(starts_))
        if key in reuse:
            return list(reuse[key][2])
        found = _shuttle_rides(at_seconds, options, starts_)
        if target is not None:  # only arrive-by searches repeat one; options and starts kept so ids stay unique
            reuse[key] = (options, starts_, found)
        return found

    def proven_until(journey):
        """How late you could set off and still catch this trip: its own departure. Not for a trip through a
        passage that keeps hours (CL-62): an earlier start can reach it closed and change what the search keeps."""
        return None if _through_passage(journey, passages) else _leave(journey)

    def run_all(at_seconds, options, starts_=starts):
        if options.boardable is not None and options.boardable is not boardable:
            options.boardable = boardable
        if options.closed_stops is None:  # every search keeps off suspended stations unless told otherwise
            options.closed_stops = segments
        options.change = change
        if options.max_rounds == router.MAX_ROUNDS:  # room for the shuttle's two extra rides (CL-84)
            options.max_rounds = rounds
        options.passage_extra = tr.STEP_FREE_CHANGE_SECONDS if step_free else 0
        # To a place: a street walk from a station to a stop near it, then the walk on, is one walk from the
        # station, which is a goal itself (BUG-83). To a station: walking along the street to it still ends a trip.
        options.goal_by_street_walk = end_label is None
        options.free_street_walk = _free_street_walk
        found = router.raptor(routes_all, serving_all, walks_open, starts_, goals, at_seconds, options)
        if walks_open is walks_all:
            return found
        # When a trip found takes a passage the MTA's files don't list (CL-62), the search is run again without
        # it, as before: a passage is a walk, and the ride it beat by a minute (the R straight to Times Sq, no
        # walking) is still worth a look. It's only open some hours, so a trip reaching it closed is dropped.
        if not any(_through_passage(j, passages) for j in found):
            return found
        usable = [j for j in found if not _through_closed_passage(j, passages)]
        return usable + router.raptor(routes_all, serving_all, walks_all, starts_, goals, at_seconds, options)

    def _shuttle_rides(at_seconds, options, starts_=starts):
        found = run_all(at_seconds, options, starts_)
        if rounds == router.MAX_ROUNDS:
            return found
        # The extra rides are for the shuttle's sake only: a trip past MAX_ROUNDS rides must take a shuttle bus.
        return [j for j in found if j["rides"] <= router.MAX_ROUNDS or any(
            p[0] == "ride" and p[1].mode == shuttle_buses.SHUTTLE_MODE for p in j["parts"])]

    base_options = router.Options(allowed=allowed(), boardable=boardable)
    target, earliest, missed = None, None, False
    if arrive_by is not None:
        target = int(arrive_by.timestamp()) - ctx.midnight
        earliest = target - arrive_window
        now = int(time.time()) - ctx.midnight
        if earliest < now < target:  # you can't leave before now
            earliest = now
        depart_seconds = _latest_departure(run, target, earliest, base_options, proven_until)
        if depart_seconds is None and ferry_ready and not ferry_requested:
            # Only the ferry gets there in time (Governors Island, say): base_options leaves NYC Ferry out unless it
            # was asked for, so try again with it and plan the rest of the trip from there (review of #43).
            ferry_options = router.Options(allowed=allowed(with_ferry=True), boardable=boardable)
            depart_seconds = _latest_departure(run, target, earliest, ferry_options, proven_until)
            if depart_seconds is not None:
                base_options = ferry_options
        if depart_seconds is None and earliest == now:
            missed, target, depart_seconds = True, None, now  # too late already: the soonest trips instead
        elif depart_seconds is None:
            if arrive_window < ARRIVE_BY_WIDE_WINDOW_SECONDS:
                return plan_timed(goal=goal, start=start, location=location, prefer=prefer, step_free=step_free, goal_point=goal_point,
                                  start_name=start_name, goal_name=goal_name, exclude=exclude, problems=problems, arrive_by=arrive_by,
                                  table=table, live=live, modes=modes, avoid=avoid, max_walk_m=max_walk_m,
                                  arrive_window=ARRIVE_BY_WIDE_WINDOW_SECONDS, suspensions=suspensions)
            return {"options": [], "timed": True, "no_service": True}
    else:
        depart_seconds = timetable.service_day(moment)[1]

    started = time.monotonic()
    found = run(depart_seconds, base_options)
    if not found and (closed or segments):  # only a suspended line goes there
        found = run(depart_seconds, router.Options(allowed=lambda r: not tr.is_rail(r) and not nycferry.is_route(r) and r not in excluded,
                                                   boardable=boardable, closed_stops={}))
    if not found and ferry_ready and not ferry_requested:  # only the ferry goes there (Governors Island, say)
        found = run(depart_seconds, router.Options(allowed=allowed(with_ferry=True), boardable=boardable))
    if not found:
        return None  # not reachable on the timetable: let the typical-times planner answer (or say no route)

    def search(options, starts_=starts):
        """Trips for one more kind of option. With a deadline, only those that make it: a kind that would
        be late is searched again, leaving earlier by as much as it was late."""
        at = depart_seconds
        got = run(at, options, starts_)
        if target is None:
            return got
        for _ in range(ARRIVE_BY_RETRIES):
            if not got or min(j["arrive"] for j in got) <= target:
                break
            at -= min(j["arrive"] for j in got) - target
            if at < earliest or time.monotonic() - started > EXTRA_SEARCH_BUDGET_SECONDS:
                break
            got = run(at, options, starts_)
        return [j for j in got if j["arrive"] <= target]

    if target is not None:
        found = found + _fewer_rides_earlier(found, target, depart_seconds, earliest, lambda at: run(at, base_options),
                                             lambda: time.monotonic() - started <= EXTRA_SEARCH_BUDGET_SECONDS)
    candidates = [j for j in found if target is None or j["arrive"] <= target]
    found = candidates or found
    candidates = list(found)
    fastest = min(found, key=lambda j: (j["arrive"], j["rides"], -_leave(j)))
    routes_of = lambda j: [p[1].route for p in j["parts"] if p[0] == "ride"]
    # Skip the fastest trip's first (then last) line together with every line making the same ride:
    # skipping only the 2 just finds the same trip on the 3, which shows as one card ("2 or 3").
    rides_of = [p for p in fastest["parts"] if p[0] == "ride"]
    first_lines, last_lines = _same_ride_lines(rides_of[0]), _same_ride_lines(rides_of[-1])
    # From a station whose only lines are the fastest trip's (Clark St: the 2 and 3), the other
    # choice starts with a short walk to a nearby station (High St: the A and C).
    # CL-89: the same search is asked for only once. A one-ride trip's first line is its last, so skipping each
    # searched the same network twice (and the disrupted, preferred-line and subway-only searches can repeat one):
    # RAPTOR answers a repeated search the same way (CL-76), so the second run only cost time.
    asked = {}  # (lines skipped, street walks) -> the search's Options

    def extra(skip=(), street_walks=True):
        key = (frozenset(skip), street_walks)
        if key in asked:
            return []
        asked[key] = router.Options(allowed=allowed(skip), boardable=boardable, street_walks=street_walks)
        return [asked[key]]

    extra_runs = extra(first_lines) + extra(last_lines) + extra(street_walks=False)
    if disrupted & set(routes_of(fastest)):
        extra_runs += extra(disrupted)
    if prefer and prefer not in routes_of(fastest):
        extra_runs += extra(set(routes_of(fastest)) - {prefer})
    # Extra searches only when they can change what's shown (the server has a tenth of a CPU):
    fastest_modes = {p[1].mode for p in fastest["parts"] if p[0] == "ride"}
    if lirr_requested and lirr_ready and fastest_modes & set(RAIL_MODES):
        extra_runs.append(router.Options(allowed=allowed(with_lirr=False), boardable=boardable))  # to compare with the LIRR
    bus_routes = {r.route for r in routes_all if r.mode == "bus"}
    express_routes = {r for r in bus_routes if bus.is_express(r)}
    regular_run = None
    if express_routes & set(routes_of(fastest)):
        # The regular-fare way. When it is a search already listed (the only express bus near by is the fastest
        # trip's last line: Washington Hts -> Parkchester, the BxM8), that one moves first and takes its part.
        regular_run = (extra(express_routes) or [asked[(frozenset(express_routes), True)]])[0]
        extra_runs = [regular_run] + [o for o in extra_runs if o is not regular_run]
    if bus_routes and "bus" in fastest_modes and not far:
        extra_runs += extra(bus_routes)  # subway only
    for n, options in enumerate(extra_runs):
        if time.monotonic() - started > EXTRA_SEARCH_BUDGET_SECONDS:
            break  # on a slow moment, answer with what we have rather than stall the server
        found_now = search(options)
        candidates += found_now
        if options is regular_run and found_now:
            # Right after the next search (skipping the fastest trip's first line), not last: on a slow server the
            # budget runs out before the last searches, and these find the cheaper trips (Codex, #309 8224923521).
            # (When the regular-fare search is itself the first-line one, CL-89, nothing comes between.)
            at = n + 1 + (0 if options is asked[(frozenset(first_lines), True)] else REGULAR_ALTERNATIVES_AFTER)
            extra_runs[at:at] = _regular_alternatives(found_now, express_routes, allowed, boardable)
        if n == 0 and not found_now and start is not None and time.monotonic() - started <= EXTRA_SEARCH_BUDGET_SECONDS:
            # The rider's station has only the fastest trip's lines (Clark St: the 2 and 3). The other
            # choice begins with a short walk to a nearby station (High St: the A and C). Searched
            # separately, so these never hide the station's own alternatives, and tagged: they only
            # ever fill the "other line" slot in _choose. With a deadline, search() keeps only those that make it.
            nearby = _nearby_starts(starts, walks_all, stations, max_walk_m)
            for j in search(options, nearby) if nearby else []:
                j["nearby_start"] = True
                candidates.append(j)
    # BUG-101 (CL-79): the station next door can also simply be the better start (the Q at 34 St-Herald Sq from
    # 34 St-Penn Station). The search never walks the street before the first ride, so it's searched from there too,
    # with every line. Step-free, only from a start that is step-free with its elevators working, to leave it.
    next_door_ok = start is not None and not _off_network(start) and (
        not step_free or (tr.is_step_free(start) and start not in blocked))
    if next_door_ok and time.monotonic() - started <= EXTRA_SEARCH_BUDGET_SECONDS:
        nearby = _nearby_starts(starts, walks_all, stations, max_walk_m)
        for j in search(router.Options(allowed=allowed(), boardable=boardable), nearby) if nearby else []:
            j["next_door_start"] = True  # only _next_door_choice may show these, not the "other line" slot
            candidates.append(j)
    if lirr_ready and not lirr_requested:
        # The LIRR, offered only when it's clearly quicker (it needs its own ticket).
        cost = _lateness(target is not None)
        best_without = min(cost(j) for j in candidates)
        candidates += [j for j in search(router.Options(allowed=allowed(with_lirr=True), boardable=boardable))
                       if any(p[0] == "ride" and p[1].mode in RAIL_MODES for p in j["parts"])
                       and cost(j) <= best_without - LIRR_MIN_SAVING_SECONDS]
    if ferry_ready and not ferry_requested and not any(p[0] == "ride" and p[1].mode == FERRY_MODE for j in candidates for p in j["parts"]):
        # NYC Ferry, offered only when it's clearly quicker (it needs its own ticket and runs to a published timetable).
        cost = _lateness(target is not None)
        best_without = min(cost(j) for j in candidates)
        candidates += [j for j in search(router.Options(allowed=allowed(with_ferry=True), boardable=boardable))
                       if any(p[0] == "ride" and p[1].mode == FERRY_MODE for p in j["parts"])
                       and cost(j) <= best_without - FERRY_MIN_SAVING_SECONDS]
    nearest = min(w for _, w in starts)
    close = [(sid, w) for sid, w in starts if w <= nearest + NEAREST_ONLY_EXTRA_SECONDS]
    if len(close) < len(starts):
        candidates += search(router.Options(allowed=allowed(), boardable=boardable, street_walks=False), close)

    if closed or segments:
        # A suspended line only when nothing else gets there. The first search can come up empty and fall
        # back to allowing it (168 St, a 1 station, with the 1 suspended), while a later search finds a
        # way that avoids it (the C from 163 St, a short walk away): then the suspended trips go.
        running = [j for j in candidates if not closed & set(routes_of(j)) and not _rides_through(j, segments)]
        candidates = running or candidates
    if target is not None:  # every search above keeps to the deadline; this makes sure a new one can't forget
        candidates, late = _on_time(candidates, target)
        missed = missed or late
        if not late:  # BUG-107: each trip on the latest trains that still make it (a passage with hours stays put)
            candidates = [j if _through_passage(j, passages) else
                          router.leave_by(j, target, change, routes_all, serving_all, segments) for j in candidates]
    if step_free:  # last line of defence: never show a step-free trip through an unusable station
        candidates = accessibility.drop_unsafe(candidates, blocked, ends)
    options = _choose(candidates, ctx, start_label, end_label, problems, step_free, prefer, arrive_by if target is not None else None)
    result = {"options": options, "timed": True, **_meta(ctx, table, step_free, elevators_known)}
    if missed:
        result["arrive_by_missed"] = True
    if step_free:  # grade (and label) every option: verified, unverified or not step-free
        result["step_free_status"] = accessibility.grade_options(options, blocked, elevators_known)
        result["not_step_free"] = accessibility.not_step_free(options, [sid for sid in (goal, start) if sid], blocked)
        result["elevator_outages_considered"] = elevators_known
    return result


def _passage_starts(starts, walks, step_free=False, blocked=()):
    """[(station, walk seconds)]: from a station, the other members of its complex that have another name, reached
    through the passage inside the fare gates (CL-71, BUG-97). From 74 St-Broadway that's Jackson Hts-Roosevelt Av
    (the E, F, M, R); from Lexington Av/53 St, 51 St (the 6). The search otherwise only walks a passage after a
    ride, so it rode the 7 one stop to 69 St and walked outside to the E. The walk is the MTA's change time
    (transfers.txt, as in tr._graph). Step-free: only a member that is step-free with its elevator working, plus the
    usual allowance for the elevators; none is added from a start that isn't step-free itself."""
    have = {sid for sid, _ in starts}
    best = {}
    for sid, secs in starts:
        if _off_network(sid) or (step_free and not (tr.is_step_free(sid) and sid not in blocked)):
            continue
        for other, minutes, inside in walks.get(sid, ()):
            if not inside or other in have or not tr.same_complex(sid, other):
                continue
            if step_free and not (tr.is_step_free(other) and other not in blocked):
                continue
            seconds = secs + minutes * 60 + (tr.STEP_FREE_CHANGE_SECONDS if step_free else 0)
            best[other] = min(seconds, best.get(other, seconds))
    return sorted(best.items())


def _nearby_starts(starts, walks, stations, max_walk_m):
    """[(station, walk seconds)]: subway stations a short street walk from the start stations,
    not already among them (same-complex siblings are). Respects the rider's walk limit.
    Only from the starts the rider is already at (no walk to them): a part of the complex reached through the
    passage inside (CL-71's _passage_starts) has a walk of its own, which a street walk from there would drop, and
    the leg would be drawn from the wrong station (Codex on #293: 5 Av -> Bryant Pk passage -> street to Times Sq
    shown as 3 min from 5 Av; it is 6.5 min and 417 m)."""
    have = {sid for sid, _ in starts}
    best = {}
    for sid, secs in starts:
        if secs or _off_network(sid):  # bus stops and ferry landings have no street walks to stations
            continue
        for other, minutes, inside in walks.get(sid, ()):
            seconds = minutes * 60
            if inside or other in have or other not in stations or seconds > NEARBY_START_WALK_SECONDS:
                continue
            best[other] = min(seconds, best.get(other, seconds))
    if not best:
        return []
    within = tr.walk_limit(list(best.items()), max_walk_m, seconds=True)
    limit = tr.walk_minutes(max_walk_m / tr.METERS_PER_KM) * 60 if max_walk_m else None
    return [(sid, w) for sid, w in within if limit is None or w <= limit]  # never walk further than asked


def _from_next_door(j):
    """A trip that starts with a street walk to another station: the "other line" search's or CL-79's."""
    return bool(j.get("nearby_start") or j.get("next_door_start"))


def _next_door_choice(walked_there, kept, cost, comparable, walking, limit, fare):
    """The trip from a station a short street walk away (BUG-101) worth showing beside `kept`, the rider's own
    station's trips, or None. It is held against the quickest of those that cost no less (`fare`, and `comparable`:
    no cheaper ticket, no fewer fares along the street), so a $6 trip isn't the yardstick for a $3 one (96 St (Q) ->
    Grand Central: Q > 5 for $6, Q > shuttle for $3, the 6 from 96 St (Lexington Av) for $3, one ride). It must get
    there NEXT_DOOR_MIN_SAVING_SECONDS sooner, walk included, or with fewer rides and no later than that one plus
    SIMILAR_SLACK_SECONDS for each ride saved. When it is cheaper than every trip from the rider's station, it only
    has to be within the usual slowness limit (`limit`). Never one that costs more than the cheapest trip shown, nor
    one needing a dearer ticket or more fares along the street than all the station's trips (Clark St -> Bellerose:
    A > Z > Q110 > E > Q43 for $6 from High St, beside A > Z > Q43 for $3; Codex on #289)."""
    own = [j for j in kept if not _from_next_door(j)]
    if not walked_there or not own:
        return None
    cheapest = min(fare(k) for k in kept)

    def worth(j):
        if fare(j) > cheapest or not any(comparable(j, o) for o in own):
            return False
        peers = [o for o in own if comparable(o, j) and fare(o) >= fare(j)]
        if not peers:
            return cost(j) <= limit
        ref = min(peers, key=lambda o: (cost(o), o["rides"]))
        if cost(j) <= cost(ref) - NEXT_DOOR_MIN_SAVING_SECONDS:
            return True
        saved = ref["rides"] - j["rides"]
        return saved > 0 and cost(j) <= cost(ref) + SIMILAR_SLACK_SECONDS * saved

    pool = [j for j in walked_there if all(j is not k for k in kept) and worth(j)]  # one already shown as the other line
    return min(pool, key=lambda j: (cost(j), j["rides"], walking(j))) if pool else None


def _own_station_lead(lead, options, next_door, fare):
    """The option to lead a depart-at answer, given the `lead` chosen so far. A trip from the station next door
    (`next_door(option)`) leads only when it arrives at least NEXT_DOOR_MIN_SAVING_SECONDS sooner than the best option
    from the rider's own station that costs no more (`fare(option)`: dollars, or None when not priced); otherwise that
    one leads and the next-door trip is still shown, after it. DeKalb Av -> Jackson Av, Sat 17:45: Q > 2 from DeKalb
    Av leads, the 2 from Nevins St (same 18:29 arrival, one change fewer, but four minutes earlier and 288 m along the
    street) follows. ChatGPT and Codex on #3 (8218886225): saving a change alone doesn't make it the lead."""
    if not next_door(lead) or fare(lead) is None:
        return lead
    own = [o for o in options if not next_door(o) and fare(o) is not None and fare(o) <= fare(lead)]
    if not own:
        return lead
    best = min(own, key=lambda o: (o["arrive_at"], o["transfers"], -o["leave_at"]))
    return best if best["arrive_at"] - lead["arrive_at"] < NEXT_DOOR_MIN_SAVING_SECONDS else lead


def _same_ride_lines(part):
    """The ride's line plus the other subway lines making the same ride (the 3 next to a 2), as in
    transit.plan_trip's alternatives. Buses, ferries and the LIRR: just the line itself."""
    _, r, _trip, i, k = part
    if r.mode in NO_SIBLING_MODES:
        return {r.route}
    visited = [(sid, (r.offsets[x] - r.offsets[i]) / 60) for x, sid in enumerate(r.stops[i:k + 1], start=i)]
    try:
        also = tr._ride_leg(r.route, r.direction, visited)["also"]
    except (KeyError, ValueError):  # a line the static line list doesn't know: skip just that one
        also = []
    return {r.route, *also}


def _train_after_bus(journey):
    """For a trip whose first ride is a local bus, its first ride on anything else (the F after the Q43). Else None."""
    rides = [p for p in journey["parts"] if p[0] == "ride"]
    if not rides or rides[0][1].mode != "bus" or bus.is_express(rides[0][1].route):
        return None
    return next((p for p in rides[1:] if p[1].mode != "bus"), None)


def _free_street_walk(a, b):
    """Whether a street walk between two stations is one of the MTA's free out-of-system transfers."""
    return fares.free_out_of_system({"id": a, "name": tr.station_name(a)}, {"id": b, "name": tr.station_name(b)})


def _street_reentries(journey):
    """Walks along the street from one subway train to another: each means paying to go through the gates
    again. Not a walk at either end of the trip, nor one to or from a bus (a free transfer), the ferry or a
    railroad, nor the MTA's free out-of-system transfers (Lexington Av/63 St to 59 St or Lexington Av/59 St)."""
    parts, count = journey["parts"], 0
    for n, p in enumerate(parts):
        if p[0] != "walk" or p[5] is True:
            continue
        before = next((q for q in reversed(parts[:n]) if q[0] == "ride"), None)
        after = next((q for q in parts[n + 1:] if q[0] == "ride"), None)
        if before and after and before[1].mode == after[1].mode == "subway" and not _free_street_walk(p[1], p[2]):
            count += 1
    return count


def _cheaper_lead(lead, options, when, pays_twice, omny_only):
    """The option to show first, given the quickest one (`lead`, after the express-bus rule): a trip that pays more
    leads only when it saves SECOND_FARE_MIN_SAVING_SECONDS over the best cheaper one on OMNY alone (no railroad,
    NYC Ferry or express-bus ticket). Dearer means paying again along the street (CL-49, `pays_twice`) or a
    higher regular fare total, such as a second fare at a second bus-subway transfer (BUG-105, CL-82: 4 Av ->
    Bellerose, D > E > Q45 > Q17 for $6 had led D > E > Q45 for $3 two and a half minutes later).
    Each fare must earn its 5 minutes: from a $9 trip to a $6 one, then from that to a $3 one. A trip that pays
    along the street gives way to one inside the gates that costs the same, never to one that costs more. `when`: smaller is
    better (arrival, or minus the departure for an arrive-by trip). Changes the order only, never the options."""
    fare = lambda o: (o.get("fare") or {}).get("total")
    while True:
        if pays_twice(lead):  # one that stays inside the gates, but never one that costs more (Codex on #296)
            cheaper = [o for o in options if not pays_twice(o) and omny_only(o)
                       and (fare(o) is None or fare(lead) is None or fare(o) <= fare(lead))]
        elif omny_only(lead) and fare(lead) is not None:
            cheaper = [o for o in options if not pays_twice(o) and omny_only(o)
                       and fare(o) is not None and fare(o) < fare(lead)]
        else:
            return lead
        if not cheaper:
            return lead
        best = min(cheaper, key=lambda o: (when(o), o["transfers"]))
        if when(best) - when(lead) >= SECOND_FARE_MIN_SAVING_SECONDS:
            return lead
        lead = best


def _meta(ctx, table, step_free, elevators_known):
    return {
        "live_feeds": len(ctx.live_used), "live_missing": len(ctx.live_missing),
        "timetable_built": table.built, "service_day": ctx.day.isoformat(),
    }


def _lateness(deadline):
    """What makes one trip better than another in time: arriving sooner, or (with a deadline to meet)
    leaving later. Smaller is better."""
    return (lambda j: -_leave(j)) if deadline else (lambda j: j["arrive"])


def _fewer_rides_earlier(found, target, depart_seconds, earliest, search, in_budget):
    """BUG-107 (CL-81): with a deadline, the base search runs from the latest departure that makes it, so a trip with
    fewer changes that needs to leave a little earlier arrives late from there and was dropped (Gun Hill Rd ->
    Queensboro Plaza by 13:00: 2 > 5 > W leaving 12:00:30 was shown alone; 2 > 7, one change fewer, leaves 11:52:30
    and is a minute late from 12:00:30). The search is run again earlier by that late trip's lateness, by
    ARRIVE_BY_FEWER_RIDES_STEP_SECONDS at least, and early enough for its first train's one before when that's in
    reach, at most
    ARRIVE_BY_RETRIES times and no more than ARRIVE_BY_FEWER_RIDES_SECONDS before
    `depart_seconds`. Returns the on-time trips found with fewer rides than every on-time one in `found` (none when
    there's no such late trip, it can't be afforded, or it would start before `earliest`)."""
    on_time = [j for j in found if j["arrive"] <= target]
    if not on_time:
        return []
    fewest = min(j["rides"] for j in on_time)
    lateness = lambda j: j["arrive"] - target
    floor = max(earliest, depart_seconds - ARRIVE_BY_FEWER_RIDES_SECONDS)
    late = [j for j in found if j["arrive"] > target and j["rides"] < fewest]
    at = depart_seconds
    for _ in range(ARRIVE_BY_RETRIES):
        if not late:
            return []
        trip = min(late, key=lateness)
        gap = _gap_to_earlier_train(trip) or 1  # the first train of its pattern: earlier ones are another pattern
        # earlier by as much as it's late (ARRIVE_BY_FEWER_RIDES_STEP_SECONDS at least), and, unless that's further back
        # than we look, early enough for its first train's one before (the next train isn't caught up by setting off sooner)
        at = at - max(lateness(trip), ARRIVE_BY_FEWER_RIDES_STEP_SECONDS)
        if _leave(trip) - gap >= floor:
            at = min(at, _leave(trip) - gap)
        at = int(at)
        if at < floor or not in_budget():
            return []
        got = search(at)
        made = [j for j in got if j["arrive"] <= target and j["rides"] < fewest]
        if made:
            return made
        late = [j for j in got if j["arrive"] > target and j["rides"] < fewest]
    return []


def _gap_to_earlier_train(journey):
    """Seconds between a trip's first train and the one before it on the same pattern (None: there is none)."""
    first = next((p for p in journey["parts"] if p[0] == "ride"), None)
    if first is None or first[2] == 0:
        return None
    _, r, trip, _i, _j = first
    return r.starts[trip] - r.starts[trip - 1]


def _latest_departure(run, target, earliest, options, proven_until=None):
    """Latest departure (seconds) from `earliest` on that still arrives by `target`, by binary search.

    CL-78: an on-time trip found from `mid` that sets off at L shows every departure up to L makes the deadline
    (it's still there to catch), so a later probe at or before L needs no search: the steps, and the answer, are
    the ones a search would give. `proven_until(trip)` gives L, or None for a trip that proves nothing."""
    low, high = earliest, target
    ok = None
    proven = None  # every departure up to this second is known to make the deadline
    for _ in range(ARRIVE_BY_STEPS):
        mid = (low + high) // 2
        if proven is not None and mid <= proven:
            ok, low = mid, mid
            continue
        found = run(mid, options)
        on_time = [j for j in found or () if j["arrive"] <= target]
        if on_time:
            ok, low = mid, mid
            if proven_until is not None:
                leaves = [t for t in map(proven_until, on_time) if t is not None and t >= mid]
                if leaves:
                    proven = max(max(leaves), proven if proven is not None else mid)
        else:
            high = mid
    return ok


def _rides_through(journey, segments):
    """Does a scheduled ride in `journey` board, leave or pass a station where its line is suspended?"""
    for p in journey["parts"]:
        if p[0] == "ride" and not p[1].live and p[1].mode != shuttle_buses.SHUTTLE_MODE:
            shut = segments.get(p[1].route)
            if shut and any(sid in shut for sid in p[1].stops[p[3]:p[4] + 1]):
                return True
    return False


def _on_time(candidates, target):
    """(the trips that arrive by `target`, or all of them if none does; whether none does). When only a fallback
    search found a way (a suspended line, NYC Ferry), every trip can be late: they're still shown, but the answer
    must then say the deadline is missed rather than look on time (A2-14, Batch B A1-6)."""
    on_time = [j for j in candidates if j["arrive"] <= target]
    return (on_time, False) if on_time or not candidates else (candidates, True)


def _out_and_back(journey):
    """True if the journey's last ride ends at the station where its first ride began (BUG-89, Account 3 on #172:
    13 of 1,698 adjacent-station step-free trips, e.g. Kings Hwy -> Avenue U on the F: F to Church Av and back).
    The rider would be back where they started; a trip like that only wins because a trip must ride before it
    ends, and the page offers the walk when nothing else is left (map.js shownOptions)."""
    rides = [p for p in journey["parts"] if p[0] == "ride"]
    return bool(rides) and rides[0][1].stops[rides[0][3]] == rides[-1][1].stops[rides[-1][4]]


def _rides_through_twice(journey):
    """True if the journey rides through some station twice (journey_checks' rule): a loop, such as Yankee Stadium ->
    Grand Central on the 4 and back up on the 6 to Parkchester (matrix case 369). The usual time limit keeps such trips
    out; the cheapest-fare search looks further (CHEAPER_FARE_SLACK_SECONDS), so it skips them (Codex on #309)."""
    visited = [r.stops[x] for p in journey["parts"] if p[0] == "ride" for (_, r, _trip, i, k) in [p] for x in range(i, k)]
    return len(visited) != len(set(visited))


def _regular_fare_limit(trips, cost, premium, best, limit):
    """How slow a regular-fare trip may be and still be offered as the one-fare choice. Counted from the quickest
    regular-fare trip, with the same allowance as `limit`, when the quickest of all is premium (the LIRR's own
    ticket or an express bus): a $3 Q43 -> F -> 2 a minute past the LIRR's cutoff must still show beside the $6
    Q43 -> F -> 3 that made it (Codex's #177 replay on #179). Never tighter than `limit`."""
    regular = [cost(j) for j in trips if not premium(j)]
    return max(limit, min(regular) + (limit - best)) if regular else limit


def _variety_order(j, cost, walking):
    """Which of several trips of one kind to add: the best in time, then fewer rides, then the one you can set
    off on later (shorter time travelling: the Q43 at 10:29 over the Q36 at 10:23 when both arrive at 12:05),
    then less walking. Explicit, so the choice never depends on the order the search found them in (#179)."""
    return cost(j), j["rides"], -_leave(j), walking(j)


def _remembered(check):
    """`check` (station -> bool), answering each station once (CL-88). RAPTOR asks the step-free rule about every stop
    it passes, tens of thousands of times per search for a few hundred stations. Only for checks whose answer can't
    change within the request: `blocked` and `ends` are fixed before the searches start."""
    answers = {}

    def remembered(sid):
        found = answers.get(sid)
        if found is None:
            found = answers[sid] = bool(check(sid))
        return found
    return remembered


def _regular_alternatives(regular, express_routes, allowed, boardable):
    """More searches for regular-fare trips when the fastest trip takes an express bus (CL-87, BUG-111): without the
    quickest regular trip's first line, then without its last line, express buses still left out. The usual
    alternative searches skip the express trip's own first and last lines, which can leave the regular-fare way with
    one answer per round: the search keeps one way to each station, so a cheaper trip arriving no later, but reaching
    a change point later, is never found. After #289's wider bus-stop search, Account 3's journey 657 (Washington Hts
    -> Parkchester, Wed 17:24) found Bx6 > 4 > 2 > Q44-SBS for $6 but not B > 4 > 2 > Q44-SBS for $3 at the same
    arrival, and journey 557 (Jamaica -> Inwood, Sat 19:52) lost Q80 > F > 1 for $6, 8 min before the next $6 trip.
    The usual searches skipping the same line don't count: they let express buses back in (657: without the Bx6,
    B > 4 > BxM8 again)."""
    quickest = min(regular, key=lambda j: (j["arrive"], j["rides"], -_leave(j)))
    rides = [p for p in quickest["parts"] if p[0] == "ride"]
    if not rides:
        return []
    runs, skips = [], []
    for lines in (_same_ride_lines(rides[0]), _same_ride_lines(rides[-1])):
        if lines in skips:  # a one-ride trip
            continue
        skips.append(lines)
        runs.append(router.Options(allowed=allowed(set(express_routes) | set(lines)), boardable=boardable))
    return runs


def _cheapest_missing(kept, sensible, cost, rail, walking, time_limit, fare_of):
    """The trip to add so that the cheapest fare stays on offer (CL-87, BUG-111), or None.
    The variety slots above judge fares by proxies (no street re-entry, no express bus, no railroad), so a trip that
    pays a second fare at its second bus-subway transfer could fill the one-fare slot: after #289's wider bus-stop
    search, Bushwick -> St George (matrix case 816) kept B46 > G > R > S79 > S78 for $6 and dropped every $3 trip
    (J > SIF > SI, 9 min later). Case 804 kept 1 > N > R > S79 > S78 for $9 and dropped A > W > SIF > SI for $6.
    When no trip kept has the lowest fare among the sensible OMNY trips (no railroad or NYC Ferry ticket) no slower
    than `time_limit` (the one-fare limit, or CHEAPER_FARE_SLACK_SECONDS from the best if that's wider), the cheapest of those is added: the quickest at that fare, then fewer rides, leaving later,
    less walking. Fares are worked out only for trips that could take part, and not at all when a trip kept
    already pays a single fare."""
    known = {}

    def fare(j):
        if id(j) not in known:
            known[id(j)] = fare_of(j)
        return known[id(j)]

    kept_fares = [fare(j) for j in kept if not rail(j)]
    kept_fares = [f for f in kept_fares if f is not None]
    if not kept_fares or min(kept_fares) <= fares.BASE:
        return None
    taken = {id(j) for j in kept}
    pool = [j for j in sensible if id(j) not in taken and not rail(j) and cost(j) <= time_limit and fare(j) is not None]
    cheaper = [j for j in pool if fare(j) < min(kept_fares)]
    if not cheaper:
        return None
    return min(cheaper, key=lambda j: (fare(j), *_variety_order(j, cost, walking)))


def _choose(journeys, ctx, start_label, end_label, problems, step_free, prefer, arrive_by):
    """Dedupe, drop pointless or much slower options, build legs, label and sort."""
    unique = {}
    for j in journeys:
        if _out_and_back(j):  # BUG-89: rides away and back to the station it boarded at; walking is the honest answer
            continue
        key = tuple((p[1].route, p[1].stops[p[3]], p[1].stops[p[4]]) for p in j["parts"] if p[0] == "ride")
        if key not in unique or (j["arrive"], -_leave(j)) < (unique[key]["arrive"], -_leave(unique[key])):
            unique[key] = j
    cost = _lateness(arrive_by is not None)
    counted = {}  # id(journey) -> street re-entries, counted once (it's asked for every pair below)
    reentries = lambda j: counted[id(j)] if id(j) in counted else counted.setdefault(id(j), _street_reentries(j))
    found = sorted(unique.values(), key=lambda j: (cost(j), j["rides"], reentries(j)))  # one fare first on a tie
    # Trips that begin with a walk to a nearby station compete only for the "other line" slot below,
    # so they never push out (or relabel) the trips from the rider's own station.
    walked_there = [j for j in found if _from_next_door(j)]
    found = [j for j in found if not _from_next_door(j)] or walked_there
    if found is walked_there:
        walked_there = []
    if not found:
        return []
    # Each extra change has to save more than two minutes, or the simpler trip wins.
    # A trip on the LIRR (its own ticket) never pushes out one that doesn't need it.
    rail = lambda j: any(p[0] == "ride" and p[1].mode in OWN_TICKET_MODES for p in j["parts"])  # railroads and NYC Ferry: own ticket
    express = lambda j: any(p[0] == "ride" and p[1].mode == "bus" and bus.is_express(p[1].route) for p in j["parts"])
    premium = lambda j: rail(j) or express(j)  # its own ticket, or the $7.25 express fare
    # Nor does one that pays a second subway fare by walking along the street (CL-49, 67 Av -> 145 St:
    # R, walk 57 St -> 7 Av, D for $6 had pushed out every $3 trip staying inside the gates).
    comparable = lambda o, j: (premium(j) or not premium(o)) and reentries(o) <= reentries(j)
    express_boardings = lambda j: sum(1 for p in j["parts"] if p[0] == "ride" and p[1].mode == "bus" and bus.is_express(p[1].route))
    # A change has to save SIMILAR_SLACK_SECONDS; one that also costs a second (or third) express fare,
    # EXPRESS_MIN_SAVING_SECONDS more each. The first express fare is judged by the lead rule in the labels below.
    slack = lambda o, j: SIMILAR_SLACK_SECONDS * (j["rides"] - o["rides"]) + \
        EXPRESS_MIN_SAVING_SECONDS * max(0, express_boardings(j) - max(express_boardings(o), 1))
    kept = []
    for j in found:
        if any(comparable(o, j) and o["rides"] < j["rides"] and cost(o) <= cost(j) + slack(o, j) for o in found):
            continue
        kept.append(j)
    no_pointless_changes = list(kept) + [
        j for j in walked_there if j.get("nearby_start")
        and not any(o["rides"] < j["rides"] and cost(o) <= cost(j) + SIMILAR_SLACK_SECONDS * (j["rides"] - o["rides"]) for o in found + walked_there)]
    # Drop a trip when another one leaves no earlier, arrives no later, with no more changes or walking.
    def walking(j):
        start = j["parts"][0]
        return (start[2] if start[0] == "start" else 0) + j["final_walk"] + sum(p[4] - p[3] for p in j["parts"] if p[0] == "walk")

    def beats(o, j):
        a = (o["arrive"], -_leave(o), o["rides"], walking(o))
        b = (j["arrive"], -_leave(j), j["rides"], walking(j))
        return all(x <= y for x, y in zip(a, b)) and a != b

    kept = [j for j in kept if not any(comparable(o, j) and beats(o, j) for o in kept if o is not j)]
    sensible = list(kept)  # no pointless changes, nothing strictly worse: the pool for "other kinds" below
    best = min(cost(j) for j in kept)
    duration = max(j["arrive"] for j in kept) - max(_leave(j) for j in kept) if arrive_by is not None else \
        best - min(_leave(j) for j in kept)
    limit = best + min(MAX_SLACK_SECONDS, max(8 * 60, duration * MAX_SLACK_SHARE))
    kept = [j for j in kept if cost(j) <= limit]
    # Show a real choice, not just near-copies of the fastest: the best trip without the LIRR (its own,
    # dearer ticket), the best by subway alone, and the best using a bus, if they're not far off.
    modes = lambda j: {p[1].mode for p in j["parts"] if p[0] == "ride"}
    reach = best + VARIETY_SLACK_SECONDS
    # A regular-fare trip is worth showing beside an express bus even when it's a good deal slower; one that
    # stays inside the gates (one fare) beside trips that all pay twice, within the usual slowness limit.
    # The one-fare limit is counted from the quickest regular-fare trip when the quickest is premium (#179).
    kinds = [(lambda j: not modes(j) & set(OWN_TICKET_MODES), reach), (lambda j: modes(j) <= {"subway"}, reach),
             (lambda j: "bus" in modes(j), reach),
             (lambda j: not reentries(j) and not premium(j), _regular_fare_limit(sensible, cost, premium, best, limit)),
             (lambda j: not express(j), best + EXPRESS_VARIETY_SLACK_SECONDS)]
    for kind, kind_limit in kinds:
        if any(kind(j) for j in kept):
            continue
        pool = [j for j in sensible if kind(j) and cost(j) <= kind_limit]
        if pool:
            kept.append(min(pool, key=lambda j: _variety_order(j, cost, walking)))
    # A different line from the start: when every trip kept boards the same line (or one making the
    # same ride: the 2 or 3), add the best one boarding another (the A from High St), even when it's a
    # little slower. It's the one to take when that line is delayed. Within the usual slowness limit.
    first_ride = lambda j: next((p for p in j["parts"] if p[0] == "ride"), None)
    quickest = min(kept, key=lambda j: (cost(j), j["rides"]))
    if first_ride(quickest) is not None:
        same_start = _same_ride_lines(first_ride(quickest))
        if all(first_ride(j) is None or first_ride(j)[1].route in same_start for j in kept):
            pool = [j for j in no_pointless_changes if not rail(j) and cost(j) <= limit
                    and first_ride(j) is not None and first_ride(j)[1].route not in same_start]
            if pool:  # the cheapest first: a backup line isn't worth a second fare (Codex on #289: A -> Z -> Q110
                # -> E -> Q43, $6 by its second bus-subway transfer, had taken this slot from A -> Z -> Q43 for $3)
                def metrics(j):
                    return tr._metrics(_legs(j, ctx, start_label, end_label, step_free), problems)

                backup = min(pool, key=lambda j: ((_priced_fare(metrics(j)) or 0) if len(pool) > 1 else 0,
                                                  cost(j), j["rides"], walking(j)))

                def dominates_backup(j):
                    # BUG-110: compare one trip at a time, using the walking metres and fare on the card.
                    if _leave(j) < _leave(backup) or j["arrive"] > backup["arrive"]:
                        return False
                    other = metrics(j)
                    price = _priced_fare(other)
                    return (price is not None and price < backup_price
                            and other["walk_m"] <= card["walk_m"] and other["transfers"] <= card["transfers"])

                card = metrics(backup)
                backup_price = _priced_fare(card)
                if backup_price is None or not any(dominates_backup(j) for j in kept):
                    kept.append(backup)
    # Another train after the bus (CL-46): a trip that starts on a local bus (the Q43 from Bellerose) has that
    # bus as its first ride in every option, so the rule above never offers another subway line after it.
    # When every bus-led trip kept takes the same train after its bus (the J or Z at Sutphin Blvd), add the
    # best one taking another (the F at 179 St), for when that line is delayed. Within the usual slowness
    # limit, counted from that bus trip (it may itself be the slower choice beside a quicker LIRR trip).
    bus_led = [j for j in kept if _train_after_bus(j) is not None and not rail(j)]
    if bus_led:
        lead = min(bus_led, key=lambda j: (cost(j), j["rides"]))
        same_train = _same_ride_lines(_train_after_bus(lead))
        if all(_train_after_bus(j)[1].route in same_train for j in bus_led):
            pool = [j for j in no_pointless_changes if not rail(j) and not express(j) and cost(j) <= cost(lead) + (limit - best)
                    and _train_after_bus(j) is not None and _train_after_bus(j)[1].route not in same_train]
            if pool:  # one that keeps you inside the fare gates first: a minute isn't worth a second fare
                kept.append(min(pool, key=lambda j: (reentries(j), cost(j), j["rides"], walking(j))))
    cheapest = _cheapest_missing(kept, [j for j in sensible if not _rides_through_twice(j)], cost, rail, walking,
                                 max(_regular_fare_limit(sensible, cost, premium, best, limit), best + CHEAPER_FARE_SLACK_SECONDS),
                                 lambda j: fares.trip_fare(_legs(j, ctx, start_label, end_label, step_free)).get("total"))
    if cheapest is not None:
        kept.append(cheapest)
    # The station next door (BUG-101, CL-79): its best trip is shown beside the rider's own station's trips, and can
    # lead, when it is clearly quicker or makes fewer changes. The trips from the rider's station all stay.
    fare_memo = {}

    def fare(j):  # what the trip costs in all, as shown (bus-subway transfers included: Codex on #289)
        if id(j) not in fare_memo:
            total = fares.trip_fare(_legs(j, ctx, start_label, end_label, step_free)).get("total")
            fare_memo[id(j)] = router.INF if total is None else total  # unpriced (a railroad ticket): never cheaper
        return fare_memo[id(j)]
    next_door = _next_door_choice(walked_there, kept, cost, comparable, walking, limit, fare)
    if next_door is not None:
        kept.append(next_door)
    options, by_routes, journey_of = [], set(), {}
    for j in kept:
        legs = _legs(j, ctx, start_label, end_label, step_free)
        rides = [leg for leg in legs if leg["kind"] == "ride"]
        # The same lines once paying twice (out along the street) and once inside the gates are two choices:
        # F -> walk -> 1 for $6, or 5 minutes later through the passage for $3 (BUG-86)
        key = (tuple(frozenset([leg["route"], *leg["also"]]) for leg in rides), reentries(j) > 0)
        if key in by_routes:
            continue
        by_routes.add(key)
        option = {"legs": legs, "labels": [], **tr._metrics(legs, problems)}
        journey_of[id(option)] = j
        option["leave_at"] = ctx.epoch(_leave(j))
        option["arrive_at"] = ctx.epoch(j["arrive"])
        option["minutes"] = round((j["arrive"] - _leave(j)) / 60)
        option["live"] = any(leg.get("live") for leg in rides)
        last_ride = rides[-1] if rides else None
        last_station = None if last_ride and last_ride.get("mode") in ("bus", FERRY_MODE) else next(
            (leg["to"]["id"] for leg in reversed(legs) if leg.get("to", {}).get("id")), None)
        option["exits"] = tr.exits_for(last_station, step_free) if last_station else []
        option["bus"] = any(leg.get("mode") == "bus" for leg in rides)
        if option["bus"]:
            schedule = bus.current()
            exact = schedule.reference_day(ctx.day)[1] if schedule else True
            # A bus after midnight can be one of the next day's trips (Buses.starts adds them), so it's only
            # exact if that day is covered too (A2-02: late on 2 Jan, the 00:20 bus is a 3 Jan stand-in).
            tomorrow_exact = None
            for leg in rides:
                if leg.get("mode") != "bus":
                    continue
                leg_exact = exact
                if leg_exact and schedule and leg.get("depart", 0) >= timetable.midnight_epoch(ctx.day + timedelta(days=1)):
                    if tomorrow_exact is None:
                        tomorrow_exact = schedule.reference_day(ctx.day + timedelta(days=1))[1]
                    leg_exact = tomorrow_exact
                if not leg_exact:  # the bundled bus schedule doesn't reach this day: times are from a stand-in week
                    option["bus_schedule_outdated"] = True
                    leg["schedule_outdated"] = True
        options.append(option)
    options = _drop_dearer_twins(options)
    if not options:
        return []
    when = (lambda o: -o["leave_at"]) if arrive_by is not None else (lambda o: o["arrive_at"])
    fastest = min(options, key=lambda o: (when(o), o["transfers"], -o["leave_at"]))
    fastest["labels"].append(tr.FASTEST)
    fewest = min(options, key=lambda o: (o["transfers"], when(o)))
    if fewest["transfers"] < fastest["transfers"]:
        fewest["labels"].append(tr.FEWEST_TRANSFERS)
    walking = min(options, key=lambda o: (o["walk_m"], when(o)))
    if walking["walk_m"] < fastest["walk_m"] - 50:
        walking["labels"].append(tr.LEAST_WALKING)
    # Say what makes the other kinds worth a look.
    fare_of = lambda o: (o.get("fare") or {}).get("total")
    ride_modes = lambda o: {leg.get("mode") or "subway" for leg in o["legs"] if leg["kind"] == "ride"}
    unpriced = lambda o: any((o.get("fare") or {}).get(k) for k in UNPRICED_FARE_FLAGS)
    priced = [o for o in options if fare_of(o) is not None and not unpriced(o)]
    if priced and fare_of(fastest) is not None:
        cheap = min(priced, key=lambda o: (fare_of(o), when(o)))
        if fare_of(cheap) < fare_of(fastest) or unpriced(fastest) and cheap is not fastest:
            cheap["labels"].append("cheapest")
    if ride_modes(fastest) != {"subway"}:
        subway = [o for o in options if ride_modes(o) == {"subway"}]
        if subway:
            min(subway, key=lambda o: when(o))["labels"].append("subway_only")
    if "bus" not in ride_modes(fastest):
        by_bus = [o for o in options if "bus" in ride_modes(o)]
        if by_bus:
            min(by_bus, key=lambda o: when(o))["labels"].append("by_bus")
    if fastest["disrupted"]:
        calm = [o for o in options if not o["disrupted"]]
        if calm:
            min(calm, key=lambda o: when(o))["labels"].append(tr.AVOIDS_DISRUPTIONS)
    # An express bus leads only when it clearly beats the regular fare (EXPRESS_MIN_SAVING_SECONDS);
    # otherwise the best regular-fare trip goes first and the express stays as the alternative.
    lead = fastest
    if _uses_express(fastest):
        regular = [o for o in options if not _uses_express(o)]
        if regular:
            best_regular = min(regular, key=lambda o: (when(o), o["transfers"]))
            if when(best_regular) - when(fastest) < EXPRESS_MIN_SAVING_SECONDS:
                lead = best_regular
    # Likewise a trip that pays a second fare, along the street or by its transfers, leads only when it clearly
    # beats a cheaper one.
    pays_twice = lambda o: reentries(journey_of[id(o)]) > 0
    omny_only = lambda o: not _uses_express(o) and not unpriced(o) and not ride_modes(o) & set(OWN_TICKET_MODES)
    lead = _cheaper_lead(lead, options, when, pays_twice, omny_only)
    # And a trip from the station next door leads a depart-at answer only when it gets there clearly sooner
    # (NEXT_DOOR_MIN_SAVING_SECONDS) than the best one from the rider's own station that costs no more. Saving a change
    # alone keeps it shown, second (DeKalb Av -> Jackson Av: Q > 2 from DeKalb Av leads; the 2 from Nevins St, same
    # arrival, four minutes earlier and 288 m along the street, follows). ChatGPT and Codex on #3 (8218886225).
    if arrive_by is None:
        lead = _own_station_lead(lead, options, lambda o: _from_next_door(journey_of[id(o)]),
                                 lambda o: None if unpriced(o) else fare_of(o))
    if arrive_by is not None:  # leave as late as possible
        options.sort(key=lambda o: (o is not lead, o is not fastest, -o["leave_at"]))
    else:
        options.sort(key=lambda o: (prefer is not None and prefer not in o["routes"], o is not lead, o is not fastest,
                                    not o["labels"], when(o) + tr.CHANGE_PENALTY_MIN * 60 * o["transfers"]))
    return options[:tr.MAX_OPTIONS]


def _priced_fare(option):
    """The option's fare in dollars, or None when part of it isn't priced (a railroad or NYC Ferry ticket)."""
    fare = option.get("fare") or {}
    if any(fare.get(k) for k in UNPRICED_FARE_FLAGS):
        return None
    return fare.get("total")


def _first_lines(option):
    """The lines that make the option's first ride (the 2 and the 3 together), or {None} for a walk."""
    ride = next((leg for leg in option.get("legs", ()) if leg.get("kind") == "ride"), None)
    return {ride["route"], *ride.get("also", ())} if ride else {None}


def _drop_dearer_twins(options):
    """BUG-100 (CL-77): drop an option that only costs more. It goes when one other option offered is cheaper, boards
    the same first train (or one making the same ride), sets off no earlier, arrives no later, changes no more often
    and walks no further: that one option is at least as good in every way and costs less.
    Case 280 (F > N, Avenue N -> Astoria): changing at Herald Sq for $3 and at Broadway-Lafayette, out along the
    street to Prince St, for $6 at the same times; the $6 one goes. A dearer option that saves walking stays (cases
    1579 and 1652: $6 to walk 282 m instead of 576 m), with its 'least walking' label, even when a third option
    walks less still but changes more or sets off earlier (Codex on #286: cases 763 and 1519).
    One boarding another line stays too: it's the backup for when that line is delayed (the "different line from
    the start" rule in _choose). Fares are compared only when both are priced. The cheaper option is strictly
    better on fare, so two options can never drop each other; the order of those left is unchanged."""
    def dominates(c, d):
        fare_c, fare_d = _priced_fare(c), _priced_fare(d)
        return (fare_c is not None and fare_d is not None and fare_c < fare_d
                and c["leave_at"] >= d["leave_at"] and c["arrive_at"] <= d["arrive_at"]
                and c["transfers"] <= d["transfers"] and c["walk_m"] <= d["walk_m"]
                and bool(_first_lines(c) & _first_lines(d)))

    return [d for d in options if not any(c is not d and dominates(c, d) for c in options)]


def _uses_express(option):
    return any(leg["kind"] == "ride" and leg.get("mode") == "bus" and bus.is_express(leg["route"]) for leg in option["legs"])


def _leave(j):
    """When you have to set off: the first train's departure minus the walk to it."""
    first = next((p for p in j["parts"] if p[0] == "ride"), None)
    start = j["parts"][0]
    walk = start[2] if start[0] == "start" else 0
    if first is None:
        return start[3] - walk
    _, r, trip, i, _ = first
    # walks between the start station and the boarding station (same complex)
    between = sum(p[4] - p[3] for p in j["parts"][1:j["parts"].index(first)] if p[0] == "walk")
    return r.starts[trip] + r.offsets[i] - walk - between


def _nycferry_ride_leg(r, i, k):
    """An NYC Ferry ride: published timetable (not live), its own ticket, landings as places."""
    names = nycferry.network()["names"].get(r.route, {})
    stops = [{**_place(sid), "min": round((r.offsets[x] - r.offsets[i]) / 60, 1)} for x, sid in enumerate(r.stops[i:k + 1], start=i)]
    return {
        "kind": "ride", "mode": FERRY_MODE, "route": r.route, "also": [], "direction": r.direction,
        "from": stops[0], "to": stops[-1], "stops": stops,
        "shape": [[s["lat"], s["lon"]] for s in stops], "color": names.get("color", "#0B4F8A"),
        "route_name": names.get("name", r.route), "scheduled": True,
        "step_free": all(s.get("accessible") for s in (stops[0], stops[-1])),
    }


def _change_seconds(sid, same_direction, step_free):
    """Time to allow for changing trains at a station (more when it means taking elevators)."""
    seconds = tr.change_seconds(sid, same_direction)
    return seconds + (tr.STEP_FREE_CHANGE_SECONDS if step_free and seconds > tr.CROSS_PLATFORM_SECONDS else 0)


def _legs(j, ctx, start_label, end_label, step_free=False):
    legs = []
    parts = j["parts"]
    prev_ride = None  # (leg, arrive seconds)
    pending_walks = []
    start = parts[0]
    if start[0] == "start" and start[2] and start_label.get("id") is None:
        walk = {"kind": "walk", "from": start_label, "to": _place(start[1]), "minutes": round(start[2] / 60, 1)}
        if not _off_network(start[1]):
            walk["entrance"] = tr.door(start[1], start_label, step_free=step_free)
        legs.append(walk)
    elif start[0] == "start" and start[2] and not _off_network(start[1]) and start[1] not in tr._siblings(start_label["id"]) \
            and tr.same_complex(start_label["id"], start[1]):
        # From a station through the passage inside to another part of the complex (_passage_starts, CL-71)
        legs.append({"kind": "walk", "from": tr._place(start_label["id"]), "to": tr._place(start[1]),
                     "minutes": round(start[2] / 60, 1), "how": tr.WALK_INSIDE})
    elif start[0] == "start" and start[2] and not _off_network(start[1]) and start[1] not in tr._siblings(start_label["id"]):
        # From a station to a nearby one on foot (see _nearby_starts): out on the street
        origin = tr._place(start_label["id"])
        walk = {"kind": "walk", "from": origin, "to": tr._place(start[1]), "minutes": round(start[2] / 60, 1), "how": tr.WALK_OUTSIDE}
        walk["exit"] = tr.door(start_label["id"], walk["to"], entering=False, step_free=step_free)
        walk["entrance"] = tr.door(start[1], origin, step_free=step_free)
        legs.append(walk)
    for p in parts[1:]:
        if p[0] == "walk":
            pending_walks.append(p)
            continue
        _, r, trip, i, k = p
        depart, arrive = r.starts[trip] + r.offsets[i], r.starts[trip] + r.offsets[k]
        board = r.stops[i]
        if r.mode == "bus":
            leg = _bus_ride_leg(r, i, k)
        elif r.mode == "ferry":
            leg = ferry.ride_leg(r, tr._place)
        elif r.mode == FERRY_MODE:
            leg = _nycferry_ride_leg(r, i, k)
        elif r.mode == shuttle_buses.SHUTTLE_MODE:
            leg = shuttle_buses.ride_leg(r, i, k)
        else:
            visited = [(sid, (r.offsets[x] - r.offsets[i]) / 60) for x, sid in enumerate(r.stops[i:k + 1], start=i)]
            leg = tr._ride_leg(r.route, r.direction, visited)
            if r.mode in RAIL_MODES:
                leg["mode"] = r.mode
        sign = r.headsign or _name(r.stops[-1])
        leg.update({
            "toward": [sign], "depart": ctx.epoch(depart), "arrive": ctx.epoch(arrive), "live": r.live,
            "minutes": round((arrive - depart) / 60, 1),
        })
        for stop, x in zip(leg["stops"], range(i, k + 1)):
            stop["time"] = ctx.epoch(r.starts[trip] + r.offsets[x])
        if prev_ride is not None:
            ready = prev_ride[1]
            walked = False
            passage = None  # seconds between two joined stations shown as one
            for w in pending_walks:
                a, b = w[1], w[2]
                minutes = round((w[4] - w[3]) / 60, 1)
                if _off_network(a) or _off_network(b):
                    # between the subway and a bus stop or ferry landing: a street walk, with the station exit/entrance
                    walk = {"kind": "walk", "from": _place(a), "to": _place(b), "minutes": minutes, "to_bus": bus.is_node(b)}
                    if _is_landing(b):
                        walk["to_ferry"] = True
                    if not _off_network(a):
                        walk["exit"] = tr.door(a, walk["to"], entering=False, step_free=step_free)
                    if not _off_network(b):
                        walk["entrance"] = tr.door(b, walk["from"], step_free=step_free)
                    if _off_network(a) and _off_network(b):
                        walk["between_stops"] = True
                    legs.append(walk)
                    ready = w[4]
                    walked = True
                    passage = None  # a passage before this walk is already in `ready`
                    continue
                if tr.same_complex(a, b) and tr.station_name(a) == tr.station_name(b):
                    if walked:  # after a shown walk: you're ready once through it, nothing more to allow
                        ready = w[4]
                    else:
                        passage = (passage or 0) + w[4] - w[3]
                    continue  # one station under two ids: part of the change of trains
                legs.append({"kind": "walk", "from": {"id": a, "name": tr.station_name(a)}, "to": {"id": b, "name": tr.station_name(b)},
                             "minutes": minutes, "transfer": True, "how": tr.WALK_INSIDE if w[5] else tr.WALK_OUTSIDE})
                ready = w[4]
                walked = True
                passage = None
            pending_walks = []
            if walked and depart - ready < 60:
                legs.append(leg)
                prev_ride = (leg, arrive)
                continue
            if r.mode == shuttle_buses.SHUTTLE_MODE:
                how = SHUTTLE_STOP  # out of the station to the shuttle bus stop
            elif prev_ride[0].get("mode") == shuttle_buses.SHUTTLE_MODE:
                how = FROM_SHUTTLE  # off the shuttle bus and into the station
            # "Wait at the … ferry landing / bus stop" only when the next ride leaves from one: off the Q43 and
            # into Jamaica-179 St, the wait is for the F inside the station (BUG-80, CL-56)
            elif r.mode == FERRY_MODE or r.route == ferry.ROUTE:  # NYC Ferry, or the Staten Island Ferry (#163)
                how = tr.FERRY_LANDING
            elif r.mode == "bus":
                how = "bus_stop"
            else:
                how = (tr.SAME_PLATFORM if prev_ride[0]["direction"] == r.direction and prev_ride[0]["to"]["id"] == board
                       and tr.same_level(board, prev_ride[0].get("route"), r.route) else tr.OTHER_PLATFORM)
            at = _place(board) if _off_network(board) else {"id": board, "name": tr.station_name(board)}
            spare = max(0, depart - ready)
            if passage is not None:
                needed = passage
            else:  # after a walk you're already where the next one leaves from
                needed = 0 if walked else _change_seconds(board, prev_ride[0]["direction"] == r.direction, step_free)
            # `minutes` is the change and the wait together; `change_minutes` is only the change.
            legs.append({"kind": "transfer", "at": at, "minutes": round(spare / 60, 1),
                         "change_minutes": round(min(needed, spare) / 60, 1), "how": how})
        pending_walks = []
        legs.append(leg)
        prev_ride = (leg, arrive)
    if end_label is not None and j["final_walk"]:
        # The search can end its walk at a bus stop or landing near the place (a street walk to it, then the
        # final walk from it). Both are one walk from where the last ride left you, so show it from there and
        # count all of it: the times add up and the exit is the station's (BUG-83, CL-59).
        origin = pending_walks[0][1] if pending_walks else j["goal"]
        seconds = sum(w[4] - w[3] for w in pending_walks) + j["final_walk"]
        walk = {"kind": "walk", "from": _place(origin), "to": end_label, "minutes": round(seconds / 60, 1), "final": True}
        if not _off_network(origin):
            walk["exit"] = tr.door(origin, end_label, entering=False, step_free=step_free)
        legs.append(walk)
    elif prev_ride and j["goal"] != prev_ride[0]["to"].get("id") and pending_walks:
        w = pending_walks[-1]
        # Not for one station under two ids, but do say it when the other "72 St" is a street walk away.
        if _name(w[1]) != _name(w[2]) or not tr.same_complex(w[1], w[2]):
            legs.append({"kind": "walk", "transfer": True, "how": tr.WALK_INSIDE if w[5] is True else tr.WALK_OUTSIDE, "from": _place(w[1]) if _off_network(w[1]) else {"id": w[1], "name": tr.station_name(w[1])},
                         "to": _place(w[2]), "minutes": round((w[4] - w[3]) / 60, 1)})
    return legs
