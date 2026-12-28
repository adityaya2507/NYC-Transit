"""A2-08 (R7): is a compiled bus schedule (data/bus.json.gz) whole and sane before it replaces the last good one?

`problems(table)` lists what's wrong with a compiled table (buses.compile_feeds' output, or a read bus.json.gz);
an empty list means it can be used. `changes(table, previous)` compares it with the table it would replace and
lists big drops (a feed that shrank a lot, routes that vanished), the usual sign of a partial download, but also
what a real service cut looks like, so those are warnings for the reviewer.

`build_bus_data` runs both before writing: a table with problems is never saved, so the last good file stays;
changes are printed as warnings. `build_bus_data --check FILE [--against OLD]` runs them on a built file, for
reviewing a bus-out-* branch, and fails on either.
test_bus_data_check.py runs it on the bundled file, so a pull request that brings in a broken schedule fails CI.
Nothing here downloads anything.
"""
import gzip
import json
from collections import Counter
from datetime import datetime, timedelta

from . import buses

# Inside the five boroughs and a little beyond (the MTA's stops reach 40.50-40.94 N, 74.26-73.70 W; a few
# express routes run just past the city line). (0, 0) or swapped coordinates fall far outside.
LAT_RANGE = (40.45, 41.00)
LON_RANGE = (-74.35, -73.60)
MAX_START_SECONDS = 48 * 3600  # GTFS times past 24:00 are normal; past 48:00 isn't
MIN_LEFT_DAYS = 0  # every feed must still run on the day it was built
SHRINK_SHARE = 0.85  # with `previous`: each feed keeps at least this share of its trip starts
ROUTE_LOSS_SHARE = 0.05  # ... and no more than this share of the routes may disappear
TABLE_KEYS = ("built", "format", "sources", "services", "stop_ids", "stops", "routes", "patterns")
DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


def read(path):
    """The raw table in a bus.json.gz (raises on a file that isn't gzip-compressed JSON)."""
    with gzip.open(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def _date(text):
    try:
        return datetime.strptime(text, "%Y%m%d").date()
    except (TypeError, ValueError):
        return None


def _feed(service_id):
    return service_id.split(":", 1)[0]


def _ints(text):
    try:
        return list(buses._unpack(text))
    except (TypeError, ValueError):
        return None


def _last_day(service):
    """The last date a service runs (calendar.txt days within start-end, plus added dates, minus removed), or None."""
    removed = {d for d in service.get("remove", ()) if _date(d)}
    days, a, b = service.get("days", ""), _date(service.get("start", "")), _date(service.get("end", ""))
    last = None
    if a and b and len(days) == 7 and "1" in days:
        day = b
        while day >= a:  # at most a week back, plus any removed dates
            if days[day.weekday()] == "1" and day.strftime("%Y%m%d") not in removed:
                last = day
                break
            day -= timedelta(days=1)
    for added in service.get("add", ()):
        when = _date(added)
        if when and added not in removed and (last is None or when > last):
            last = when
    return last


def trip_starts(table):
    """{feed: number of trip starts} (one per trip per service)."""
    out = Counter()
    for p in table.get("patterns") or ():
        for sid, packed in (p.get("trips") or {}).items():
            out[_feed(sid)] += len(_ints(packed) or ())
    return out


def problems(table):
    """What's wrong with a compiled bus table, as short sentences (empty: nothing found)."""
    if not isinstance(table, dict):
        return ["not a bus table"]
    missing = [k for k in TABLE_KEYS if k not in table]
    if missing:
        return [f"missing parts: {', '.join(missing)}"]
    shapes = {"services": dict, "stops": dict, "routes": dict, "stop_ids": list, "patterns": list, "sources": list}
    wrong = [k for k, kind in shapes.items() if not isinstance(table[k], kind)]  # Muse on #224: list, don't raise
    if wrong:
        return [f"wrong kind of data for: {', '.join(wrong)}"]
    out = []
    if table["format"] != 2:
        out.append(f"format {table['format']!r}, expected 2")
    built = _date(str(table["built"])[:10].replace("-", ""))
    if built is None:
        out.append(f"built time {table['built']!r} isn't a date")
    feeds = set(buses.FEEDS)
    if set(table["sources"]) != feeds:
        out.append(f"feeds {sorted(table['sources'])}, expected {sorted(feeds)}")

    # Services: calendar.txt rows (days, start, end) and calendar_dates.txt (add, remove).
    services = table["services"]
    for sid, s in services.items():
        days, start, end = s.get("days", ""), s.get("start", ""), s.get("end", "")
        if len(days) != 7 or set(days) - {"0", "1"}:
            out.append(f"service {sid}: days {days!r}")
        if (start or end) and (_date(start) is None or _date(end) is None):
            out.append(f"service {sid}: dates {start!r}-{end!r}")
        elif start and _date(start) > _date(end):
            out.append(f"service {sid}: starts {start} after it ends {end}")
        bad = [d for d in list(s.get("add", ())) + list(s.get("remove", ())) if _date(d) is None]
        if bad:
            out.append(f"service {sid}: exception dates {bad[:3]}")
    # Each feed must have a service that has trips AND really runs on some day (Codex on #224: a feed whose only
    # service has days "0000000" and no added dates, or whose only future service has no trips, can't run a bus).
    with_trips = {sid for p in table["patterns"] if isinstance(p, dict) for sid in (p.get("trips") or {})}
    last_run = {}
    for sid in with_trips & set(services):
        day = _last_day(services[sid])
        if day is not None:
            last_run[_feed(sid)] = max(last_run.get(_feed(sid), day), day)
    for feed in sorted(feeds & set(table["sources"])):
        last = last_run.get(feed)
        if last is None:
            out.append(f"feed {feed}: no service with trips runs on any day")
        elif built and (last - built).days < MIN_LEFT_DAYS:
            out.append(f"feed {feed}: its buses stop running {last:%Y%m%d}, before it was built ({built:%Y%m%d})")

    # Stops: ids, names, coordinates.
    stop_ids, stops = table["stop_ids"], table["stops"]
    if len(set(stop_ids)) != len(stop_ids):
        dup = [sid for sid, n in Counter(stop_ids).items() if n > 1]
        out.append(f"{len(dup)} duplicate stop ids, e.g. {dup[:3]}")
    for sid in stop_ids:
        stop = stops.get(sid)
        if not stop or len(stop) != 3:
            out.append(f"stop {sid}: missing")
            continue
        name, lat, lon = stop
        if not str(name).strip():
            out.append(f"stop {sid}: no name")
        if not (isinstance(lat, (int, float)) and isinstance(lon, (int, float))
                and LAT_RANGE[0] <= lat <= LAT_RANGE[1] and LON_RANGE[0] <= lon <= LON_RANGE[1]):
            out.append(f"stop {sid}: coordinates {lat}, {lon} outside New York")

    # Patterns: stops, times, services, routes.
    used_feeds = Counter()
    for n, p in enumerate(table["patterns"]):
        label = f"pattern {n} ({p.get('route')!r})"
        if p.get("route") not in table["routes"]:
            out.append(f"{label}: route not in the route list")
        seq, offsets = _ints(p.get("stops")), _ints(p.get("offsets"))
        if seq is None or offsets is None:
            out.append(f"{label}: unreadable stops or times")
            continue
        if len(seq) < 2 or len(seq) != len(offsets):
            out.append(f"{label}: {len(seq)} stops, {len(offsets)} times")
        if any(i < 0 or i >= len(stop_ids) for i in seq):
            out.append(f"{label}: a stop index outside the stop list")
        if any(b < a for a, b in zip(offsets, offsets[1:])) or (offsets and offsets[0] != 0):
            out.append(f"{label}: times go backwards or don't start at 0")
        trips = p.get("trips") or {}
        if not trips:
            out.append(f"{label}: no trips")
        for sid, packed in trips.items():
            starts = _ints(packed)
            if sid not in services:
                out.append(f"{label}: unknown service {sid}")
            if not starts or starts != sorted(starts) or starts[0] < 0 or starts[-1] >= MAX_START_SECONDS:
                out.append(f"{label}: trip starts for {sid} missing, unsorted or out of range")
            else:
                used_feeds[_feed(sid)] += len(starts)
        for key in ("no_pickup", "no_dropoff"):
            if key in p:
                flags = _ints(p[key])
                if flags is None or any(i < 0 or i >= len(seq) for i in flags):
                    out.append(f"{label}: {key} positions outside the pattern")
    for feed in sorted(feeds):
        if not used_feeds.get(feed):
            out.append(f"feed {feed}: no trips")

    return out


def changes(table, previous):
    """Big drops against the table it would replace, as short sentences: a feed that lost more than
    1 - SHRINK_SHARE of its trip starts, or more than ROUTE_LOSS_SHARE of the routes gone. A new MTA pick can
    really cut service, so these are for a person to look at, not a reason to refuse the file on their own."""
    if not isinstance(previous, dict) or not previous.get("patterns"):
        return []
    out = []
    before, after = trip_starts(previous), trip_starts(table)
    for feed in sorted(set(buses.FEEDS)):
        if before.get(feed) and after.get(feed, 0) < SHRINK_SHARE * before[feed]:
            out.append(f"feed {feed}: {after.get(feed, 0)} trip starts, down from {before[feed]}")
    gone = set(previous.get("routes") or ()) - set(table.get("routes") or ())
    if previous.get("routes") and len(gone) > ROUTE_LOSS_SHARE * len(previous["routes"]):
        out.append(f"{len(gone)} of {len(previous['routes'])} routes gone, e.g. {sorted(gone)[:5]}")
    return out
