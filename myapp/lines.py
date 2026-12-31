"""The Lines pages: the network status dashboard and one page per subway line.

GET /lines/                -> network dashboard (lines.html)
GET /lines/<route>/        -> one line (line.html)
GET /lines/planned/        -> planned service changes calendar (planned.html)
GET /api/lines/<route>/    -> everything about one line, in one request
"""
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.utils import timezone

from . import planned, timetable
from . import transit as tr
from .mta import SUBWAY_ROUTES, all_alerts, route_statuses
from .models import ServiceAlert
from .bounded_cache import BoundedCache
from .singleflight import Flights

NEW_YORK = ZoneInfo("America/New_York")
PLANNED_AHEAD_DAYS = 14
# Time bands riders recognise, (name, start hour, end hour) on the service day.
BANDS = [("early", 0, 6), ("am_rush", 6, 10), ("midday", 10, 15), ("pm_rush", 15, 19), ("evening", 19, 24)]
DAY_TYPES = ["weekday", "saturday", "sunday"]
MIN_PATTERN_SHARE = 0.03  # patterns run by fewer of the line's trains than this are left out (odd one-offs)
MAX_SKIPPED_SHOWN = 40


def _context(page, **extra):
    from .views import _page_context

    return _page_context(page, **extra)


def lines_page(request):
    warm_up()  # someone looking at the network will likely open a line next
    return render(request, "myapp/lines.html", _context("lines"))


def line_page(request, route):
    route = route.upper()
    if route not in SUBWAY_ROUTES:
        raise Http404("No such line")
    return render(request, "myapp/line.html", _context("line", route=route))


def planned_page(request):
    return render(request, "myapp/planned.html", _context("planned"))


def _next_day(kind, today):
    """The next date (from today) that is a weekday / Saturday / Sunday."""
    for i in range(8):
        d = today + timedelta(days=i)
        wd = d.weekday()
        if (kind == "weekday" and wd < 5) or (kind == "saturday" and wd == 5) or (kind == "sunday" and wd == 6):
            return d
    return today


# CX-16: kept by entries, bytes and age, instead of emptied all at once past 200 keys and never expired. A key is one
# line on one day under one timetable, so a day's keys are useless after it; 26 h covers a day plus the overnight.
PATTERN_CACHE_ENTRIES = 200
PATTERN_CACHE_BYTES = 16 * 1024 * 1024  # a line's patterns are up to ~60 KB (2017 fixture)
PATTERN_CACHE_SECONDS = 26 * 3600
_pattern_cache = BoundedCache(PATTERN_CACHE_ENTRIES, PATTERN_CACHE_BYTES, PATTERN_CACHE_SECONDS)
_MISSING = object()
_flights = Flights()  # CX-14: overlapping misses for the same line build its patterns or diagram once


def service_patterns(route, today=None):
    """Cached per line, day and timetable version (the work is the same all day)."""
    table = timetable.current()
    if table is None:
        return None
    today = today or timezone.now().astimezone(NEW_YORK).date()
    key = (route, today, table.built, id(table))
    hit = _pattern_cache.get(key, _MISSING)
    if hit is not _MISSING:
        return hit

    def build():
        patterns = _service_patterns(route, today)
        _pattern_cache[key] = patterns
        return patterns
    return _flights.do(("patterns",) + key, build)


def _service_patterns(route, today=None):
    """How the line actually runs, from the MTA timetable: each stopping pattern, where it goes,
    which stations it skips, and trains per hour by day type and time of day.

    Returns None when the timetable isn't loaded (yet)."""
    table = timetable.current()
    if table is None:
        return None
    today = today or timezone.now().astimezone(NEW_YORK).date()
    mine = [i for i, p in enumerate(table.patterns) if p["route"] == route]
    if not mine:
        return {"patterns": [], "built": table.built}
    # Every station the line serves in each direction, in the order of its longest pattern.
    groups = {}  # (dir, stops tuple) -> stats
    totals = {}
    for kind in DAY_TYPES:
        day = _next_day(kind, today)
        services = timetable._active_services(table.services, day)
        for i in mine:
            p = table.patterns[i]
            starts = [s for sid in services for s in p["trips"].get(sid, ())]
            if not starts:
                continue
            key = (p["dir"], tuple(p["stops"]))
            g = groups.setdefault(key, {"dir": p["dir"], "stops": p["stops"], "minutes": round(p["offsets"][-1] / 60),
                                        "headsign": p.get("headsign", ""), "counts": {}})
            for s in starts:
                hour = (s // 3600) % 24
                band = next(b for b, lo, hi in BANDS if lo <= hour < hi)
                g["counts"][f"{kind}:{band}"] = g["counts"].get(f"{kind}:{band}", 0) + 1
                totals[p["dir"]] = totals.get(p["dir"], 0) + 1
    # Merge patterns that are the same stops with different timings (already keyed by stops).
    out = []
    for (direction, stops), g in groups.items():
        trips = sum(g["counts"].values())
        if totals.get(direction) and trips / totals[direction] < MIN_PATTERN_SHARE:
            continue
        first, last = stops[0], stops[-1]
        skipped = _skipped(stops, [q["stops"] for (d, _), q in groups.items()
                                   if d == direction and q is not g and sum(q["counts"].values()) / totals[direction] >= MIN_PATTERN_SHARE])
        per_hour = {}
        for key, n in g["counts"].items():
            kind, band = key.split(":")
            lo, hi = next((lo, hi) for b, lo, hi in BANDS if b == band)
            per_hour[key] = round(n / (hi - lo), 1)
        out.append({
            "dir": direction,
            "from": {"id": first, "name": tr.station_name(first)},
            "to": {"id": last, "name": tr.station_name(last)},
            "stops": len(stops),
            "minutes": g["minutes"],
            "express": bool(skipped),
            "skipped": [{"id": s, "name": tr.station_name(s)} for s in skipped[:MAX_SKIPPED_SHOWN]],
            "skipped_count": len(skipped),
            "trips": trips,
            "per_hour": per_hour,
            "stop_ids": list(stops),
        })
    merged = {}
    for p in out:
        key = (p["dir"], p["from"]["id"], p["to"]["id"], tuple(s["id"] for s in p["skipped"]))
        if key not in merged:
            merged[key] = p
            continue
        m = merged[key]
        m["trips"] += p["trips"]
        for k, v in p["per_hour"].items():
            m["per_hour"][k] = round(m["per_hour"].get(k, 0) + v, 1)
    out = sorted(merged.values(), key=lambda p: (p["dir"], -p["trips"]))
    # Scheduled average wait per direction and time band: half the gap between trains.
    waits = {}
    for direction in sorted({p["dir"] for p in out}):
        for kind in DAY_TYPES:
            for band, lo, hi in BANDS:
                tph = sum(p["per_hour"].get(f"{kind}:{band}", 0) for p in out if p["dir"] == direction)
                waits.setdefault(direction, {})[f"{kind}:{band}"] = round(30 / tph, 1) if tph else None
    return {"patterns": out, "scheduled_wait_min": waits, "built": table.built,
            "bands": [b for b, _, _ in BANDS], "day_types": DAY_TYPES}


def _skipped(stops, others):
    """Stations this pattern runs through without stopping: between two of its consecutive stops,
    another pattern of the line stops there. (Branches don't count: they aren't between its stops.)"""
    mine = set(stops)
    skipped = []
    for a, b in zip(stops, stops[1:]):
        for other in others:
            if a in other and b in other:
                i, j = other.index(a), other.index(b)
                if i < j:
                    for sid in other[i + 1:j]:
                        if sid not in mine and sid not in skipped:
                            skipped.append(sid)
    return skipped




# ---------- the route diagram ----------

# Lines that share most of their track and are run as one service (the J and Z: when the Z
# runs, it's part of the J's skip-stop / express pattern). Their pages show both.
SISTERS = {"J": ["Z"], "Z": ["J"]}
MAX_COLUMNS = 6
TRAIN_STOPS_SHOWN = 40
DIAGRAM_CACHE_ENTRIES = 100
DIAGRAM_CACHE_BYTES = 16 * 1024 * 1024  # a diagram is up to ~60 KB (2017 fixture)
DIAGRAM_CACHE_SECONDS = 26 * 3600  # keyed by day too
_diagram_cache = BoundedCache(DIAGRAM_CACHE_ENTRIES, DIAGRAM_CACHE_BYTES, DIAGRAM_CACHE_SECONDS)


def group_of(route):
    return [route] + SISTERS.get(route, [])


def _layout(route):
    """Rows of a vertical schematic, north at the top, from the line's track patterns.

    The longest pattern is the trunk (lane 0). Every stretch another pattern runs that the
    trunk doesn't is a branch in its own lane, drawn beside the trunk from where it leaves the
    trunk (`north`) to where it rejoins it (`south`); either end may be open (a terminal)."""
    seqs = [(r, p["stops"]) for r in group_of(route) for p in tr.lines().get(r, []) if p.get("stops")]
    if not seqs:
        return None
    _, main = max(seqs, key=lambda s: (len(s[1]), s[0] == route))  # the longest, own line on ties
    display = list(reversed(main))  # stops are listed south to north
    placed = set(main)
    runs = []
    for r, seq in sorted(seqs, key=lambda s: -len(s[1])):
        i = 0
        while i < len(seq):
            if seq[i] in placed:
                i += 1
                continue
            j = i
            while j < len(seq) and seq[j] not in placed:
                j += 1
            run = list(reversed(seq[i:j]))  # north first
            south = seq[i - 1] if i > 0 else None
            north = seq[j] if j < len(seq) else None
            pos = display.index(north) + 1 if north is not None else display.index(south)
            display[pos:pos] = run
            placed.update(run)
            runs.append({"stops": run, "north": north, "south": south, "route": r})
            i = j
    # Stations only some timetable patterns stop at, between two stations that are next to each
    # other on the diagram (local stops on an express line, e.g. the 4 at night), go in between.
    infill = {}
    for r in group_of(route):
        for p in (service_patterns(r) or {}).get("patterns", []):
            seq = p["stop_ids"] if p["dir"] != "S" else list(reversed(p["stop_ids"]))
            i = 0
            while i < len(seq):
                if seq[i] in placed:
                    i += 1
                    continue
                j = i
                while j < len(seq) and seq[j] not in placed:
                    j += 1
                if i > 0 and j < len(seq):
                    south, north = seq[i - 1], seq[j]
                    n_at = display.index(north)
                    if n_at + 1 < len(display) and display[n_at + 1] == south:
                        run = list(reversed(seq[i:j]))
                        display[n_at + 1:n_at + 1] = run
                        placed.update(run)
                        for sid in run:
                            infill[sid] = south
                i = j
    row = {sid: k for k, sid in enumerate(display)}
    lanes = {sid: 0 for sid in main}
    used = []  # (lane, top row, bottom row)
    branches = []
    for b in runs:
        top = row[b["north"]] if b["north"] is not None else row[b["stops"][0]]
        bottom = row[b["south"]] if b["south"] is not None else row[b["stops"][-1]]
        lane = 1
        while any(l == lane and not (bottom < t or top > bt) for l, t, bt in used):
            lane += 1
        used.append((lane, top, bottom))
        for sid in b["stops"]:
            lanes[sid] = lane
        branches.append({
            "lane": lane, "route": b["route"], "first": row[b["stops"][0]], "last": row[b["stops"][-1]],
            "join_north": row[b["north"]] if b["north"] is not None else None,
            "join_south": row[b["south"]] if b["south"] is not None else None,
            "toward": tr.station_name(b["stops"][-1] if b["south"] is None else b["stops"][0]),
        })
    for sid, neighbour in infill.items():
        lanes[sid] = lanes.get(neighbour, 0)
    return {"order": display, "lanes": lanes, "trunk": {"first": row[main[-1]], "last": row[main[0]]}, "branches": branches,
            "lane_count": 1 + max((b["lane"] for b in branches), default=0)}


def _columns(route, rows_ids):
    """Service patterns of the line (and its sister) as diagram columns: which stops each one
    serves, which way it runs and how often, from the timetable. Most-run first.

    Patterns that serve the same stations on the diagram are one column (whichever way they run,
    and whatever they do off the line, e.g. a reroute). A column is express where, between two
    of its stops, another column stops; it's skip-stop when it and its sister line each skip
    stations the other serves."""
    rowset = set(rows_ids)
    cols = {}
    for r in group_of(route):
        sp = service_patterns(r)
        if not sp:
            continue
        for p in sp["patterns"]:
            seq = p["stop_ids"] if p["dir"] != "S" else list(reversed(p["stop_ids"]))
            mine = [sid for sid in seq if sid in rowset]
            if len(mine) < 2:
                continue
            key = (r, frozenset(mine))
            c = cols.get(key)
            if c is None:
                c = cols[key] = {"route": r, "seq": mine, "dirs": set(), "per_hour": {}, "trips": 0, "off_route": []}
            c["dirs"].add(p["dir"])
            c["trips"] += p["trips"]
            by_dir = c["per_hour"].setdefault(p["dir"], {})
            for k, v in p["per_hour"].items():
                by_dir[k] = round(by_dir.get(k, 0) + v, 1)
            for sid in p["stop_ids"]:
                name = tr.station_name(sid)
                if sid not in rowset and name not in c["off_route"]:
                    c["off_route"].append(name)
    out = sorted(cols.values(), key=lambda c: (c["route"] != route, -c["trips"]))
    for c in out:
        c["skipped"] = _passed(c["seq"], [o["seq"] for o in out if o is not c])
    # The column with the most stations is the local service, whatever a reroute makes it skip.
    fullest = max(out, key=lambda c: len(c["seq"])) if out else None
    for c in out:
        served = set(c["seq"])
        c["stops"] = [sid for sid in rows_ids if sid in served]
        c["express"] = bool(c["skipped"]) and c is not fullest
        c["skipped_count"] = len(c["skipped"])
        c["skip_stop"] = any(o["route"] != c["route"] and set(c["skipped"]) & set(o["seq"]) and set(o["skipped"]) & served
                             for o in out)
        c["dirs"] = sorted(c["dirs"])
        c["first"] = tr.station_name(c["stops"][0])
        c["last"] = tr.station_name(c["stops"][-1])
        c["off_route"] = c["off_route"][:8]
    for c in out:
        del c["seq"], c["skipped"]
    return out[:MAX_COLUMNS], max(0, len(out) - MAX_COLUMNS)


def _passed(seq, others):
    """Stations another pattern stops at, between two stations both patterns serve, that `seq`
    doesn't stop at: what this pattern runs through. (Unlike _skipped, the two shared stations
    needn't be consecutive stops of `seq`, so skip-stop pairs like the J and Z are found both ways.)"""
    mine = {s: i for i, s in enumerate(seq)}
    out = []
    for other in others:
        at = {s: i for i, s in enumerate(other)}
        shared = [s for s in other if s in mine]
        for a, b in zip(shared, shared[1:]):
            if mine[a] < mine[b]:
                for sid in other[at[a] + 1:at[b]]:
                    if sid not in mine and sid not in out:
                        out.append(sid)
    return out


def diagram(route):
    """Everything the route diagram draws, cached per timetable build."""
    table = timetable.current()
    key = (route, table.built if table else None, timezone.now().astimezone(NEW_YORK).date())
    hit = _diagram_cache.get(key)
    if hit is not None:
        return hit
    return _flights.do(("diagram",) + key, lambda: _build_diagram(route, table, key))


def _build_diagram(route, table, key):
    layout = _layout(route)
    if layout is None:
        return None
    enriched = {}
    for r in group_of(route):
        data = tr.strip_map(r) or {}
        for s in data.get("stops", []) + [x for b in data.get("branches", []) for x in b["stops"]]:
            enriched.setdefault(s["id"], s)
    stations = {s["id"]: s for s in tr.catalog()["stations"]}
    served_by = {r: {sid for p in tr.lines().get(r, []) for sid in p["stops"]} for r in group_of(route)}
    rows = []
    for sid in layout["order"]:
        e = enriched.get(sid, {})
        st = stations.get(sid, {})
        rows.append({
            "id": sid, "name": st.get("name") or tr.station_name(sid), "lane": layout["lanes"].get(sid, 0),
            "borough": st.get("borough", ""), "transfers": [t for t in e.get("transfers", []) if t not in group_of(route)],
            "ada": e.get("ada", "none"), "service": e.get("service"), "terminal": e.get("terminal", False),
            "routes": [r for r in group_of(route) if sid in served_by[r]],
        })
    columns, more = _columns(route, layout["order"])
    out = {"rows": rows, "trunk": layout["trunk"], "branches": layout["branches"], "lane_count": layout["lane_count"],
           "columns": columns, "more_columns": more, "group": group_of(route),
           "bands": [b for b, _, _ in BANDS], "day_types": DAY_TYPES, "timetable": bool(table)}
    if table is not None:
        _diagram_cache[key] = out
    return out


_warmed = set()
WARM_START_DELAY_SECONDS = 90
WARM_PAUSE_SECONDS = 1.5


def warm_up():
    """Work out every line's patterns and diagram in the background once per timetable build
    and day, so the first visitor to a line page (or the comparison) doesn't wait for it."""
    import threading

    table = timetable.current()
    if table is None or timetable.downloads_allowed() is False:
        return
    key = (table.built, timezone.now().astimezone(NEW_YORK).date())
    if key in _warmed:
        return
    _warmed.add(key)

    def run():
        # Free hosting has a sliver of CPU: start after the startup rush, and pause between lines
        # so requests (and the host's health check) are never starved while this runs.
        time.sleep(WARM_START_DELAY_SECONDS)
        for route in SUBWAY_ROUTES:
            try:
                diagram(route)
            except Exception:  # a bad line mustn't stop the others; the page will retry it
                pass
            time.sleep(WARM_PAUSE_SECONDS)

    threading.Thread(target=run, daemon=True).start()


def _boroughs(rows):
    seen = []
    for r in rows:
        if r["borough"] and r["borough"] not in seen:
            seen.append(r["borough"])
    return seen


# ---------- live: trains with schedule comparison ----------

def live_trains(route, now=None):
    """(trains on the line and its sister, feed health). Trains carry their remaining stops and,
    when they match a timetable trip, how far behind schedule they are at their next stop."""
    from . import schedule, trains

    now = now or time.time()
    try:
        live = trains.all_trains(now=now, routes=group_of(route), upcoming=TRAIN_STOPS_SHOWN)
    except Exception:
        return None, {}
    feeds = live["feeds"]
    if not any(f.get("ok") for f in feeds.values()):
        return None, feeds
    out = []
    for t in live["trains"]:
        scheduled = schedule.scheduled_at(t["route"], t["dir"], t.get("origin"), t.get("date"), t["next"]["id"])
        delay = schedule.delay_seconds(t["next"]["at"], scheduled)
        out.append({
            **{k: t[k] for k in ("id", "route", "dir", "toward", "status", "prev", "next", "leave", "reach", "upcoming",
                                 "remaining", "express", "stale")},
            "delay": delay, "punctuality": schedule.label(delay), "scheduled_next": scheduled,
        })
    return out, feeds


def _feed_age(feeds):
    ages = [f["age"] for f in feeds.values() if f.get("ok") and f.get("age") is not None]
    return min(ages) if ages else None


def _live_summary(route, trains_now, feeds, patterns):
    """The numbers in the page header, each with what it rests on."""
    from . import reliability, schedule
    from .arrivals import FEED_FOR_ROUTE, _cache as feed_cache

    out = {"trains": None, "on_time": None, "matched": 0, "gap_min": None, "feed_age": _feed_age(feeds)}
    if trains_now is not None:
        mine = [t for t in trains_now if t["route"] == route]
        out["trains"] = {"N": sum(t["dir"] == "N" for t in mine), "S": sum(t["dir"] == "S" for t in mine)}
        known = [t["delay"] for t in mine if t["delay"] is not None]
        out["matched"] = len(known)
        if len(known) >= 3:
            out["on_time"] = round(sum(1 for d in known if d < schedule.LATE_SECONDS) / len(known), 3)
    feed = FEED_FOR_ROUTE.get(route)
    if feed in feed_cache:
        gap = reliability._observed_headways(cache={feed: feed_cache[feed]}).get(route)
        out["gap_min"] = round(gap / 60, 1) if gap else None
    return out


def _alert_dict(a):
    return {"id": a.alert_id, "type": a.alert_type, "header": a.header, "description": a.description,
            "routes": a.route_list, "start": a.start_time, "end": a.end_time, "kind": planned.kind_of(a.alert_type),
            "stations": [s["id"] for s in planned._stations_of(a)]}


def line_api(request, route):
    """GET /api/lines/<route>/ -> status, alerts, planned work, elevators, the route diagram,
    service patterns, live trains (with schedule comparison) and a short history summary."""
    from . import elevators, official, reliability
    from .views import refresh_if_stale

    route = route.upper()
    if route not in SUBWAY_ROUTES:
        return JsonResponse({"error": "Unknown line."}, status=404)
    warm_up()
    warning = refresh_if_stale()
    now = timezone.now()
    statuses = route_statuses()
    status = statuses.get(route, {"status": "Good Service", "alerts": 0, "upcoming": 0, "notices": 0})
    group = group_of(route)
    alerts = [_alert_dict(a) for a in all_alerts() if set(group) & set(a.route_list) and a.is_active(now)]
    today = now.astimezone(NEW_YORK)
    start = today.replace(hour=0, minute=0, second=0, microsecond=0)
    upcoming = [e for e in planned.occurrences(start, start + timedelta(days=PLANNED_AHEAD_DAYS), route=route)
                if datetime.fromisoformat(e["start"]) > now]
    try:
        outages, _ = elevators.get_outages()
    except Exception:
        outages = []
    outages = [o for o in outages if set(group) & set(o.get("lines", []))]
    stops = tr.line_stops(route) or {}
    for s in stops.get("stops", []):
        s["step_free"] = tr.is_step_free(s["id"])
    patterns = service_patterns(route)
    drawing = diagram(route)
    trains_now, feeds = live_trains(route)
    try:
        history = reliability.summary(days=30, route=route)
        history = {"enough": history["enough"], "snapshots": history["snapshots"],
                   "line": history["lines"].get(route), "collecting_since": history["collecting_since"]}
    except Exception:
        history = None
    rows = drawing["rows"] if drawing else []
    response = JsonResponse({
        "route": route,
        "group": group,
        "updated": now.isoformat(),
        "warning": warning,
        "status": status,
        "sister_status": {r: statuses.get(r, {}).get("status", "Good Service") for r in group if r != route},
        "alerts": alerts,
        "planned": upcoming[:60],
        "elevators": outages,
        "line": stops,
        "boroughs": _boroughs(rows),
        "stations": len(rows),
        "step_free": sum(1 for r in rows if r["ada"] == "full"),
        "patterns": patterns,
        "diagram": drawing,
        "trains": trains_now,
        "feeds": feeds,
        "live": _live_summary(route, trains_now, feeds, patterns),
        "history": history,
        "official": official.latest(route),
    })
    response["Cache-Control"] = "no-store"
    return response


def live_api(request, route):
    """GET /api/lines/<route>/live/ -> just the moving parts (trains, status, alerts), for
    refreshing the diagram every 30 s without re-sending the whole line."""
    from .views import refresh_if_stale

    route = route.upper()
    if route not in SUBWAY_ROUTES:
        return JsonResponse({"error": "Unknown line."}, status=404)
    refresh_if_stale()
    now = timezone.now()
    group = group_of(route)
    statuses = route_statuses()
    trains_now, feeds = live_trains(route)
    response = JsonResponse({
        "route": route, "updated": now.isoformat(), "now": int(now.timestamp()),
        "status": statuses.get(route, {"status": "Good Service"}),
        "sister_status": {r: statuses.get(r, {}).get("status", "Good Service") for r in group if r != route},
        "alerts": [_alert_dict(a) for a in all_alerts() if set(group) & set(a.route_list) and a.is_active(now)],
        "trains": trains_now, "feeds": feeds,
        "live": _live_summary(route, trains_now, feeds, None),
    })
    response["Cache-Control"] = "no-store"
    return response


# ---------- departure board ----------

BOARD_HORIZON_SECONDS = 90 * 60
BOARD_ROWS_PER_DIRECTION = 8


def board(route, station_id, now=None):
    """Next trains of the line (and its sister) at one station, each way: live predictions
    matched to the timetable, then scheduled-only trains beyond what the live feed covers."""
    from . import schedule
    from .arrivals import FEED_FOR_ROUTE, feed_data, source_age
    from .planner import LIVE_MAX_AGE_SECONDS

    now = now or time.time()
    group = group_of(route)
    st = tr.station(station_id)
    if st is None:
        return None
    gtfs = set(st["gtfs_stop_ids"])
    names = {g: s["name"] for s in tr.catalog()["stations"] for g in s["gtfs_stop_ids"]}
    live_rows, feeds = {"N": [], "S": []}, {}
    tracked = set()  # (route, direction, start seconds, date) of trips the live feed knows about, running or cancelled
    for feed in sorted({FEED_FOR_ROUTE[r] for r in group if r in FEED_FOR_ROUTE}):
        try:
            data = feed_data(feed)
        except Exception:
            feeds[feed] = {"ok": False}
            continue
        age = source_age(data, now)
        if age is None or age > LIVE_MAX_AGE_SECONDS:
            # The station board's rule (feed_is_live, CX-18): predictions of unknown or old age don't stand in
            # for the timetable, and don't hide its trains as "covered by the live feed".
            feeds[feed] = {"ok": False, "age": None if age is None else int(age)}
            continue
        feeds[feed] = {"ok": True, "age": int(age)}
        for trip in [*data["trips"], *data.get("cancelled", ())]:
            if trip.get("origin") is not None:
                tracked.add((timetable.ROUTE_NAMES.get(trip["route"], trip["route"]), trip.get("dir"), trip["origin"], trip.get("date")))
        for trip in data["trips"]:
            route_name = timetable.ROUTE_NAMES.get(trip["route"], trip["route"])
            if route_name not in group or trip["last"] in gtfs:
                continue
            for stop_id, _dep, arr in trip["stops"]:
                if stop_id.rstrip("NS") in gtfs and now - 30 <= arr <= now + BOARD_HORIZON_SECONDS:
                    scheduled = schedule.scheduled_at(route_name, trip["dir"], trip.get("origin"), trip.get("date"), station_id)
                    delay = schedule.delay_seconds(arr, scheduled)
                    live_rows[trip["dir"]].append({
                        "route": route_name, "express": trip["route"].endswith("X"), "toward": names.get(trip["last"], trip["last"]),
                        "at": int(arr), "scheduled": scheduled if delay is not None else None, "delay": delay,
                        "punctuality": schedule.label(delay), "source": "live", "trip": trip["id"],
                    })
                    break
    any_live = any(f.get("ok") for f in feeds.values())
    out = {}
    for direction in ("N", "S"):
        rows = sorted(live_rows[direction], key=lambda r: r["at"])
        matched = {(r["route"], r["scheduled"]) for r in rows if r["scheduled"]}
        last_live = rows[-1]["at"] if rows else (now if any_live else None)
        planned_rows = []
        for d in schedule.departures(group, direction, station_id, now, BOARD_HORIZON_SECONDS):
            if (d["route"], d["at"]) in matched:
                continue
            if last_live is not None and d["at"] <= last_live:
                continue  # the live feed covers this stretch: a missing train there isn't "scheduled"
            if (d["route"], direction, d["origin"], d["date"]) in tracked:
                continue  # cancelled, or it skips this station: the timetable is wrong about it (BUG-38)
            planned_rows.append({"route": d["route"], "express": False, "toward": tr.station_name(d["last"]), "at": d["at"],
                                 "scheduled": d["at"], "delay": None, "punctuality": None, "source": "scheduled"})
        out[direction] = (rows + planned_rows)[:BOARD_ROWS_PER_DIRECTION]
    line = tr.line_stops(route) or {}
    return {
        "station": {"id": st["id"], "name": st["name"], "lines": st.get("lines", []), "ada": tr._ada(st["id"])},
        "route": route, "group": group, "updated": int(now),
        "toward": {"N": line.get("north"), "S": line.get("south")},
        "departures": out, "feeds": feeds, "live": any_live, "feed_age": _feed_age(feeds),
        "timetable": timetable.current() is not None,
    }


def board_api(request, route):
    """GET /api/lines/<route>/board/?station=ID -> the departure board for one station."""
    from .views import refresh_if_stale

    route = route.upper()
    if route not in SUBWAY_ROUTES:
        return JsonResponse({"error": "Unknown line."}, status=404)
    data = board(route, request.GET.get("station", ""))
    if data is None:
        return JsonResponse({"error": "Unknown station."}, status=404)
    refresh_if_stale()
    now = timezone.now()
    group = group_of(route)
    sid = data["station"]["id"]
    data["alerts"] = [
        _alert_dict(a) for a in all_alerts()
        if set(group) & set(a.route_list) and a.is_active(now) and a.alert_type != "Station Notice"
    ]
    for a in data["alerts"]:
        a["here"] = sid in a["stations"]
    response = JsonResponse(data)
    response["Cache-Control"] = "no-store"
    return response


# ---------- analytics and comparisons ----------

ANALYTICS_DAYS = (1, 7, 30, 90)


def _days(request, default=30):
    try:
        days = int(request.GET.get("days", default))
    except ValueError:
        days = default
    return days if days in ANALYTICS_DAYS else default


def analytics_api(request, route):
    """GET /api/lines/<route>/analytics/?days=30 -> our own observations in depth (heatmap,
    peak / off-peak / weekend, disruption timeline, series) plus the MTA's official monthly figures."""
    from . import official, reliability

    route = route.upper()
    if route not in SUBWAY_ROUTES:
        return JsonResponse({"error": "Unknown line."}, status=404)
    days = _days(request)
    rows = reliability.rows_for(days)
    base = reliability.summary(days, route=route, rows=rows)
    response = JsonResponse({
        "route": route,
        "days": days,
        "snapshots": base["snapshots"],
        "enough": base["enough"],
        "collecting_since": base["collecting_since"],
        "covered_hours": base["covered_hours"],
        "line": base["lines"].get(route),
        "network": base["network"],
        "series": base["series"],
        "episodes": base.get("episodes", []),
        "detail": reliability.analytics(route, days, rows=rows),
        "official": official.for_route(route),
        "methods": {k: base[k] for k in ("method", "wait_method", "delay_method")},
        "thresholds": {"snapshots": reliability.MIN_SNAPSHOTS, "cell": reliability.MIN_CELL_SNAPSHOTS,
                       "segment": reliability.MIN_SEGMENT_SNAPSHOTS, "waits": reliability.MIN_HEADWAY_SAMPLES},
    })
    response["Cache-Control"] = "public, max-age=120"
    return response


def _scheduled_per_hour(route, day_type, band):
    sp = service_patterns(route)
    if not sp:
        return None
    total = sum(p["per_hour"].get(f"{day_type}:{band}", 0) for p in sp["patterns"])
    return round(total / 2, 1)  # both directions counted: trains per hour each way


def current_band(now=None):
    local = (now or timezone.now()).astimezone(NEW_YORK)
    day_type = "weekday" if local.weekday() < 5 else "saturday" if local.weekday() == 5 else "sunday"
    band = next(b for b, lo, hi in BANDS if lo <= local.hour < hi)
    return day_type, band


def compare_api(request):
    """GET /api/lines/compare/?routes=A,J&days=30 -> lines side by side: our observations,
    the MTA's official figures (last 12 months), scheduled frequency now, accessibility, planned work."""
    from . import official, reliability

    routes = [r for r in (request.GET.get("routes") or "").upper().split(",") if r in SUBWAY_ROUTES] or list(SUBWAY_ROUTES)
    days = _days(request)
    summary = reliability.summary(days, rows=reliability.rows_for(days))
    now = timezone.now()
    day_type, band = current_band(now)
    start = now.astimezone(NEW_YORK).replace(hour=0, minute=0, second=0, microsecond=0)
    planned_counts = {}
    for e in planned.occurrences(start, start + timedelta(days=PLANNED_AHEAD_DAYS)):
        if e["planned"]:
            for r in e["routes"]:
                planned_counts.setdefault(r, set()).add(e["id"])
    official.current()  # start a download if we have nothing yet
    out = {}
    for r in routes:
        drawing = diagram(r)
        rows = drawing["rows"] if drawing else []
        mine = [x for x in rows if r in x["routes"]]
        out[r] = {
            "observed": summary["lines"].get(r),
            "official": official.latest(r),
            "scheduled_per_hour": _scheduled_per_hour(r, day_type, band),
            "stations": len(mine),
            "step_free": sum(1 for x in mine if x["ada"] == "full"),
            "planned_14d": len(planned_counts.get(r, ())),
        }
    response = JsonResponse({"days": days, "snapshots": summary["snapshots"], "enough": summary["enough"],
                             "now": {"day_type": day_type, "band": band}, "lines": out,
                             "min_snapshots": reliability.MIN_SNAPSHOTS})
    response["Cache-Control"] = "public, max-age=120"
    return response


def compare_page(request):
    return render(request, "myapp/compare.html", _context("compare"))
