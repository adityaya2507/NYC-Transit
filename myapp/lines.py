"""The Lines pages: the network status dashboard and one page per subway line.

GET /lines/                -> network dashboard (lines.html)
GET /lines/<route>/        -> one line (line.html)
GET /lines/planned/        -> planned service changes calendar (planned.html)
GET /api/lines/<route>/    -> everything about one line, in one request
"""
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.utils import timezone

from . import planned, timetable
from . import transit as tr
from .mta import SUBWAY_ROUTES, route_statuses
from .models import ServiceAlert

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


_pattern_cache = {}


def service_patterns(route, today=None):
    """Cached per line, day and timetable version (the work is the same all day)."""
    table = timetable.current()
    if table is None:
        return None
    today = today or timezone.now().astimezone(NEW_YORK).date()
    key = (route, today, table.built, id(table))
    if key not in _pattern_cache:
        if len(_pattern_cache) > 200:
            _pattern_cache.clear()
        _pattern_cache[key] = _service_patterns(route, today)
    return _pattern_cache[key]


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


def line_api(request, route):
    """GET /api/lines/<route>/ -> status, alerts, planned work, elevators, stops, patterns, trains."""
    from . import elevators, reliability, trains
    from .views import refresh_if_stale

    route = route.upper()
    if route not in SUBWAY_ROUTES:
        return JsonResponse({"error": "Unknown line."}, status=404)
    warning = refresh_if_stale()
    now = timezone.now()
    status = route_statuses().get(route, {"status": "Good Service", "alerts": 0, "upcoming": 0, "notices": 0})
    alerts = [
        {"id": a.alert_id, "type": a.alert_type, "header": a.header, "description": a.description,
         "routes": a.route_list, "start": a.start_time, "end": a.end_time, "kind": planned.kind_of(a.alert_type)}
        for a in ServiceAlert.objects.all() if route in a.route_list and a.is_active(now)
    ]
    today = now.astimezone(NEW_YORK)
    start = today.replace(hour=0, minute=0, second=0, microsecond=0)
    upcoming = [e for e in planned.occurrences(start, start + timedelta(days=PLANNED_AHEAD_DAYS), route=route)
                if datetime.fromisoformat(e["start"]) > now]
    try:
        outages, _ = elevators.get_outages()
    except Exception:
        outages = []
    outages = [o for o in outages if route in o.get("lines", [])]
    stops = tr.line_stops(route) or {}
    for s in stops.get("stops", []):
        s["step_free"] = tr.is_step_free(s["id"])
    try:
        live = trains.all_trains(routes=[route])
        feeds_ok = any(f.get("ok") for f in live["feeds"].values())
        live_trains = [{k: t[k] for k in ("id", "dir", "toward", "status", "next", "stale")} for t in live["trains"]] if feeds_ok else None
    except Exception:
        live_trains = None
    try:
        history = reliability.summary(days=30, route=route)
        history = {"enough": history["enough"], "snapshots": history["snapshots"],
                   "line": history["lines"].get(route), "collecting_since": history["collecting_since"]}
    except Exception:
        history = None
    response = JsonResponse({
        "route": route,
        "updated": now.isoformat(),
        "warning": warning,
        "status": status,
        "alerts": alerts,
        "planned": upcoming[:60],
        "elevators": outages,
        "line": stops,
        "patterns": service_patterns(route),
        "trains": live_trains,
        "history": history,
    })
    response["Cache-Control"] = "no-store"
    return response
