"""How reliable each line has been: built from our own record of the MTA's feeds.

Collection. Every sync (at most once a minute, and at least every 10 minutes thanks to the
push-alert cron) can write a snapshot of every line's status, no more often than SNAPSHOT_EVERY.
Right after, a background thread reads all eight subway feeds once and adds three measurements
to the same snapshot (so a user's request never waits for them):

- "_headway": per line, the median gap between the trains predicted at its busiest platform.
  Half the gap is the average wait for someone who turns up at a random time.
- "_trains": per line, how many trains the feed is tracking.
- "_delay": per line, [median seconds behind schedule, share 5+ min behind, trains matched],
  from matching live trains to their timetable trip (see schedule.py).

From those snapshots we work out, per line and for the whole network:
- problem share: the share of snapshots in which the line had delays or a service change,
- disruptions: runs of consecutive problem snapshots, how many and how long they lasted,
- time series, a weekday x hour heatmap, and peak / off-peak / weekend comparisons.

None of this is the MTA's own on-time performance; official monthly figures come from
official.py. Every number says how many observations it rests on, and comes back as null
instead of a number until there are enough of them.

GET /api/reliability/?days=30            network + every line
GET /api/reliability/?days=7&route=F     adds the F's disruption list and series
"""
import logging
import statistics
import threading
import time
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db import close_old_connections, connection, transaction
from django.http import JsonResponse
from django.utils import timezone

from .models import StatusSnapshot

NEW_YORK = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
SNAPSHOT_EVERY = timedelta(minutes=5)
SNAPSHOT_DAYS = 90
MIN_SNAPSHOTS = 12  # fewer than this (an hour's worth) and we don't call it a statistic
MIN_HEADWAY_SAMPLES = 12
MIN_SERIES_SNAPSHOTS = 3  # a chart point needs at least this many snapshots behind it
MIN_CELL_SNAPSHOTS = 3  # a heatmap cell needs this many
MIN_SEGMENT_SNAPSHOTS = 12  # peak / off-peak / weekend comparisons need this many
GAP_BREAKS_EPISODE = timedelta(minutes=30)  # a line unobserved for this long: we don't know, so its episode ends
GOOD = {"Good Service"}
PLANNED_PREFIX = "Planned"
META_PREFIX = "_"  # snapshot keys that aren't lines
HEADWAY_KEY = "_headway"
TRAINS_KEY = "_trains"
DELAY_KEY = "_delay"
FEED_FRESH_SECONDS = 120
HEADWAY_WINDOW_SECONDS = 60 * 60
MIN_TRAINS_FOR_HEADWAY = 3
RUSH_HOURS = set(range(6, 10)) | set(range(16, 20))  # the MTA's peak: 6-10 AM and 4-8 PM on weekdays
CACHE_SECONDS = 60
_record_lock = threading.Lock()  # makes checking + writing a snapshot atomic (CX-17)

log = logging.getLogger(__name__)


def is_line(key):
    return not key.startswith(META_PREFIX)


# ---------- collection ----------

def _observed_headways(now_epoch=None, cache=None):
    """{route: median seconds between predicted trains at its busiest platform}, from feeds
    downloaded in the last two minutes (never downloads anything itself)."""
    from . import arrivals

    now_epoch = now_epoch or time.time()
    per_route = {}
    for feed, (fetched, data) in list((cache if cache is not None else arrivals._cache).items()):
        if now_epoch - fetched > FEED_FRESH_SECONDS or feed in arrivals.RAIL_FEEDS:
            continue
        index = data.get("index", data) if isinstance(data, dict) else {}
        for stop_id, items in index.items():
            by_route = {}
            for when, route, _last in items:
                if now_epoch <= when <= now_epoch + HEADWAY_WINDOW_SECONDS:
                    by_route.setdefault(route, []).append(when)
            for route, times in by_route.items():
                if len(times) >= MIN_TRAINS_FOR_HEADWAY and len(times) > len(per_route.get(route, [])):
                    per_route[route] = sorted(times)
    out = {}
    for route, times in per_route.items():
        gaps = [b - a for a, b in zip(times, times[1:]) if b > a]
        if gaps:
            out[route] = int(statistics.median(gaps))
    return out


def measure(now_epoch=None, feeds=None, table=None):
    """Read every subway feed once and measure each line: (headways, trains, delays).
    `feeds` = {feed: parsed data} for tests; otherwise they're fetched (in parallel)."""
    from concurrent.futures import ThreadPoolExecutor

    from . import arrivals, schedule
    from . import transit as tr
    from .timetable import ROUTE_NAMES

    now_epoch = now_epoch or time.time()
    if feeds is None:
        names = [f for f in arrivals.FEEDS if f not in arrivals.RAIL_FEEDS]  # subway headways only

        def get(feed):
            try:
                return feed, arrivals.feed_data(feed)
            except Exception:
                return feed, None

        with ThreadPoolExecutor(max_workers=len(names)) as pool:
            feeds = {f: d for f, d in pool.map(get, names) if d is not None}
    headways = _observed_headways(now_epoch, {f: (now_epoch, d) for f, d in feeds.items()})
    by_gtfs = {g: s["id"] for s in tr.catalog()["stations"] for g in s["gtfs_stop_ids"]}
    trains, delays = {}, {}
    for data in feeds.values():
        for trip in data.get("trips", []):
            route = ROUTE_NAMES.get(trip["route"], trip["route"])
            ahead = [(sid, arr) for sid, _dep, arr in trip["stops"] if arr >= now_epoch - 30]
            if not ahead:
                continue
            trains[route] = trains.get(route, 0) + 1
            station = by_gtfs.get(ahead[0][0].rstrip("NS"))
            scheduled = schedule.scheduled_at(route, trip["dir"], trip.get("origin"), trip.get("date"), station, table)
            delay = schedule.delay_seconds(ahead[0][1], scheduled)
            if delay is not None:
                delays.setdefault(route, []).append(delay)
    delay_stats = {
        r: [int(statistics.median(d)), round(sum(1 for x in d if x >= schedule.LATE_SECONDS) / len(d), 3), len(d)]
        for r, d in delays.items()
    }
    return headways, trains, delay_stats


def _measure_into(snapshot_id):
    """Background: add the feed measurements to a snapshot that was just written."""
    try:
        headways, trains, delays = measure()
        snap = StatusSnapshot.objects.get(pk=snapshot_id)
        data = dict(snap.statuses)
        if headways:
            data[HEADWAY_KEY] = headways
        if trains:
            data[TRAINS_KEY] = trains
        if delays:
            data[DELAY_KEY] = delays
        snap.statuses = data
        snap.save(update_fields=["statuses"])
        transaction.on_commit(_invalidate_history)
    except Exception:
        log.exception("snapshot measurement failed")
    finally:
        close_old_connections()


def record(statuses, now=None, headways=None, background=True):
    """Save a snapshot if the last one is old enough. Returns True if one was written."""
    now = now or timezone.now()
    with _record_lock:  # reserve: two callers together must not both write (CX-17)
        last = StatusSnapshot.objects.only("taken_at").first()
        if last and now - last.taken_at < SNAPSHOT_EVERY:
            return False
        data = {r: s.get("status", "") for r, s in statuses.items()}
        if headways is not None:  # given (tests): no feed reading
            if headways:
                data[HEADWAY_KEY] = headways
        snap = StatusSnapshot.objects.create(taken_at=now, statuses=data)
        transaction.on_commit(_invalidate_history)
    if headways is None:
        from .timetable import downloads_allowed  # same switch: no network in tests

        if not downloads_allowed():
            pass
        elif background:
            threading.Thread(target=_measure_into, args=(snap.pk,), daemon=True).start()
        else:
            _measure_into(snap.pk)
    deleted, _ = StatusSnapshot.objects.filter(taken_at__lt=now - timedelta(days=SNAPSHOT_DAYS)).delete()
    if deleted:
        transaction.on_commit(_invalidate_history)
    return True


# ---------- reading ----------

def kind(status):
    if not status or status in GOOD:
        return "good"
    if status.startswith(PLANNED_PREFIX) or status in ("Planned Work", "Station Notice"):
        return "planned"
    return "bad"


# Allow common 1, 30 and 90 day windows together at the usual sampling rate.
MAX_HISTORY_ROWS = (1 + 30 + SNAPSHOT_DAYS) * (timedelta(days=1) // SNAPSHOT_EVERY) + 3
MAX_HISTORY_WINDOWS = 8
_cache = {}  # days -> chronological rows, shared read-only
_history_lock = threading.Lock()
_history_pending = {}
_HISTORY_WAIT_SECONDS = 2
_history_minute = None
_history_generation = 0


def _invalidate_history():
    global _history_generation
    with _history_lock:
        _history_generation += 1
        _cache.clear()


def _rows(since):
    return list(StatusSnapshot.objects.filter(taken_at__gte=since).order_by("taken_at").values_list("taken_at", "statuses"))


def rows_for(days, now=None):
    """Share committed history locally for one minute. Other writers expire at rollover."""
    global _history_minute, _history_generation
    now = now or timezone.now()
    since = now - timedelta(days=days)
    # Never publish uncommitted data or hide a transaction's own changes.
    if connection.in_atomic_block or (connection.connection is not None and not connection.get_autocommit()):
        return _rows(since)

    minute = int(now.timestamp() // CACHE_SECONDS)
    with _history_lock:
        if minute != _history_minute:
            _history_minute = minute
            _history_generation += 1
            _cache.clear()
        if days in _cache:
            return _cache[days]
        generation = _history_generation
        key = (generation, days)
        pending = _history_pending.get(key)
        if pending is None:
            _history_pending[key] = ready = threading.Event()

    if pending is not None:
        # Bound added latency. Never reuse a result from an invalidated generation.
        if pending.wait(_HISTORY_WAIT_SECONDS):
            with _history_lock:
                if generation == _history_generation and days in _cache:
                    return _cache[days]
        # Timeout, error, oversized result, eviction or invalidation.
        return _rows(since)

    try:
        rows = _rows(since)  # no lock across database I/O
        with _history_lock:
            # A commit or rollover may have raced the query. Never repopulate
            # the cache with its old result, or overwrite a concurrent winner.
            if generation == _history_generation and days not in _cache and len(rows) <= MAX_HISTORY_ROWS:
                while _cache and (len(_cache) >= MAX_HISTORY_WINDOWS or
                                  sum(map(len, _cache.values())) + len(rows) > MAX_HISTORY_ROWS):
                    _cache.pop(next(iter(_cache)))
                _cache[days] = rows
        return rows
    finally:
        with _history_lock:
            del _history_pending[key]
            ready.set()


def _episodes(rows, route):
    """Runs of consecutive 'bad' snapshots for one line: [(start, end, status)].

    Continuity is per line (CX-43): a snapshot that doesn't list the line says nothing about
    it, so it doesn't count as seeing the line. If the line itself goes unobserved for more
    than GAP_BREAKS_EPISODE, its episode ends, however many snapshots other lines had."""
    episodes, current = [], None
    previous_time = None  # when this line was last observed
    for taken, statuses in rows:
        if route not in statuses:
            continue
        bad = kind(statuses[route]) == "bad"
        gap = previous_time is not None and taken - previous_time > GAP_BREAKS_EPISODE
        if current and (not bad or gap):
            episodes.append(current)
            current = None
        if bad:
            if current is None:
                current = [taken, taken, statuses[route]]
            else:
                current[1] = taken
        previous_time = taken
    if current:
        episodes.append(current)
    return [(s, e + SNAPSHOT_EVERY, status) for s, e, status in episodes]


def _minutes(delta):
    return round(delta.total_seconds() / 60)


def _delays(rows):
    """{route: [(median seconds, late share, n)]} across snapshots."""
    out = {}
    for _, statuses in rows:
        for r, v in (statuses.get(DELAY_KEY) or {}).items():
            out.setdefault(r, []).append(v)
    return out


def _delay_summary(samples):
    """Average over snapshots of the per-snapshot median delay and late share."""
    if len(samples) < MIN_SERIES_SNAPSHOTS:
        return None, None, sum(s[2] for s in samples)
    return (round(statistics.mean(s[0] for s in samples) / 60, 1),
            round(statistics.mean(s[1] for s in samples), 3), sum(s[2] for s in samples))


def summary(days=30, now=None, route=None, bucket=None, rows=None):
    now = now or timezone.now()
    rows = rows if rows is not None else rows_for(days, now)
    lines, waits = {}, {}
    for _, statuses in rows:
        for r, status in statuses.items():
            if r == HEADWAY_KEY:
                for wr, gap in (status or {}).items():
                    waits.setdefault(wr, []).append(gap)
                continue
            if not is_line(r):
                continue
            entry = lines.setdefault(r, {"samples": 0, "good": 0, "planned": 0, "bad": 0})
            entry["samples"] += 1
            entry[kind(status)] += 1
    delays = _delays(rows)
    out = {}
    for r, e in lines.items():
        n = e["samples"]
        eps = _episodes(rows, r)
        durations = [_minutes(en - st) for st, en, _ in eps]
        gaps = waits.get(r, [])
        median_late, late_share, matched = _delay_summary(delays.get(r, []))
        out[r] = {
            "samples": n,
            "good_share": round(e["good"] / n, 3),
            "planned_share": round(e["planned"] / n, 3),
            "problem_share": round(e["bad"] / n, 3),
            "disruptions": len(eps),
            "disruption_minutes_avg": round(statistics.mean(durations)) if durations else None,
            "disruption_minutes_max": max(durations) if durations else None,
            "headway_samples": len(gaps),
            "observed_wait_min": round(statistics.mean(gaps) / 2 / 60, 1) if len(gaps) >= MIN_HEADWAY_SAMPLES else None,
            "observed_headway_min": round(statistics.median(gaps) / 60, 1) if len(gaps) >= MIN_HEADWAY_SAMPLES else None,
            "delay_median_min": median_late,
            "late_share": late_share,
            "trains_matched": matched,
        }
    first = StatusSnapshot.objects.order_by("taken_at").values_list("taken_at", flat=True).first()
    network = None
    if rows:
        def bad_count(st):
            return sum(1 for r, s in st.items() if is_line(r) and kind(s) == "bad")

        shares = [bad_count(st) / max(1, sum(1 for r in st if is_line(r))) for _, st in rows]
        network = {
            "problem_share": round(statistics.mean(shares), 3),
            "lines_affected_avg": round(statistics.mean(bad_count(st) for _, st in rows), 1),
            "disruptions": sum(v["disruptions"] for v in out.values()),
        }
    result = {
        "days": days,
        "snapshots": len(rows),
        "enough": len(rows) >= MIN_SNAPSHOTS,
        "collecting_since": first.isoformat() if first else None,
        "covered_hours": round((rows[-1][0] - rows[0][0]).total_seconds() / 3600, 1) if len(rows) > 1 else 0,
        "method": "share of status snapshots (every ~5-10 min) in which the line had delays or service changes",
        "wait_method": "half the median gap between predicted trains at each line's busiest platform, from the live feeds at each snapshot",
        "delay_method": "live trains matched to their timetable trip at each snapshot; minutes behind schedule at the next stop",
        "network": network,
        "lines": out,
    }
    bucket = bucket or ("hour" if days <= 2 else "day")
    result["series"] = series(rows, bucket, route)
    if route:
        eps = _episodes(rows, route)
        result["route"] = route
        result["episodes"] = [
            {"start": s.isoformat(), "end": e.isoformat(), "minutes": _minutes(e - s), "status": status}
            for s, e, status in eps[-50:]
        ][::-1]
    return result


def series(rows, bucket="day", route=None):
    """[{"t": iso start of bucket, "n": snapshots, "network": share, "line": share, "wait", "late"}].
    Buckets with too few snapshots get null values (a gap, not a guess)."""
    buckets = {}
    for taken, statuses in rows:
        local = taken.astimezone(NEW_YORK)
        start = local.replace(minute=0, second=0, microsecond=0) if bucket == "hour" else local.replace(hour=0, minute=0, second=0, microsecond=0)
        # Key on the instant (CX-42): datetimes in one zone compare and hash without their DST
        # fold, so November's two 01:00 hours would otherwise share one bucket.
        key = start.astimezone(UTC)
        b = buckets.setdefault(key, {"start": start, "n": 0, "bad": 0, "lines": 0, "line_bad": 0, "line_n": 0, "waits": [], "late": []})
        b["n"] += 1
        for r, s in statuses.items():
            if r == HEADWAY_KEY:
                if route and route in (s or {}):
                    b["waits"].append(s[route])
                continue
            if r == DELAY_KEY:
                if route and route in (s or {}):
                    b["late"].append(s[route])
                continue
            if not is_line(r):
                continue
            b["lines"] += 1
            if kind(s) == "bad":
                b["bad"] += 1
            if route and r == route:
                b["line_n"] += 1
                b["line_bad"] += kind(s) == "bad"
    out = []
    for key in sorted(buckets):
        b = buckets[key]
        ok = b["n"] >= MIN_SERIES_SNAPSHOTS
        point = {"t": b["start"].isoformat(), "n": b["n"], "network": round(b["bad"] / b["lines"], 3) if ok and b["lines"] else None}
        if route:
            point["line"] = round(b["line_bad"] / b["line_n"], 3) if ok and b["line_n"] else None
            point["wait"] = round(statistics.mean(b["waits"]) / 2 / 60, 1) if len(b["waits"]) >= MIN_SERIES_SNAPSHOTS else None
            enough = len(b["late"]) >= MIN_SERIES_SNAPSHOTS
            point["delay"] = round(statistics.mean(x[0] for x in b["late"]) / 60, 1) if enough else None
            point["late"] = round(statistics.mean(x[1] for x in b["late"]), 3) if enough else None
        out.append(point)
    return out


def segment_of(local):
    """'peak' (weekday rush hours), 'offpeak' (other weekday hours) or 'weekend'."""
    if local.weekday() >= 5:
        return "weekend"
    return "peak" if local.hour in RUSH_HOURS else "offpeak"


def analytics(route, days=30, now=None, rows=None):
    """One line in depth: weekday x hour heatmap, peak / off-peak / weekend, disruption timeline.
    Cells and segments without enough snapshots are null, with their counts."""
    now = now or timezone.now()
    rows = rows if rows is not None else rows_for(days, now)
    cells = {}  # (weekday, hour) -> [n, bad]
    segs = {s: {"n": 0, "bad": 0, "waits": [], "late": []} for s in ("peak", "offpeak", "weekend")}
    for taken, statuses in rows:
        if route not in statuses:
            continue
        local = taken.astimezone(NEW_YORK)
        bad = kind(statuses[route]) == "bad"
        c = cells.setdefault((local.weekday(), local.hour), [0, 0])
        c[0] += 1
        c[1] += bad
        seg = segs[segment_of(local)]
        seg["n"] += 1
        seg["bad"] += bad
        gap = (statuses.get(HEADWAY_KEY) or {}).get(route)
        if gap:
            seg["waits"].append(gap)
        late = (statuses.get(DELAY_KEY) or {}).get(route)
        if late:
            seg["late"].append(late)
    heatmap = [
        {"day": d, "hour": h, "n": cells.get((d, h), [0, 0])[0],
         "share": round(cells[(d, h)][1] / cells[(d, h)][0], 3) if cells.get((d, h), [0])[0] >= MIN_CELL_SNAPSHOTS else None}
        for d in range(7) for h in range(24)
    ]
    segments = {}
    for name, s in segs.items():
        enough = s["n"] >= MIN_SEGMENT_SNAPSHOTS
        median_late, late_share, matched = _delay_summary(s["late"])
        segments[name] = {
            "n": s["n"],
            "problem_share": round(s["bad"] / s["n"], 3) if enough else None,
            "wait_min": round(statistics.mean(s["waits"]) / 2 / 60, 1) if len(s["waits"]) >= MIN_HEADWAY_SAMPLES else None,
            "wait_samples": len(s["waits"]),
            "delay_median_min": median_late,
            "late_share": late_share,
            "trains_matched": matched,
        }
    eps = _episodes(rows, route)
    return {
        "route": route,
        "days": days,
        "snapshots": len(rows),
        "from": rows[0][0].isoformat() if rows else None,
        "to": rows[-1][0].isoformat() if rows else None,
        "heatmap": heatmap,
        "min_cell": MIN_CELL_SNAPSHOTS,
        "segments": segments,
        "timeline": [{"start": s.isoformat(), "end": e.isoformat(), "minutes": _minutes(e - s), "status": st} for s, e, st in eps],
    }


def reliability_api(request):
    try:
        days = max(1, min(SNAPSHOT_DAYS, int(request.GET.get("days", 30))))
    except ValueError:
        days = 30
    route = (request.GET.get("route") or "").upper() or None
    bucket = request.GET.get("bucket") if request.GET.get("bucket") in ("hour", "day") else None
    response = JsonResponse(summary(days, route=route, bucket=bucket))
    response["Cache-Control"] = "public, max-age=300"
    return response
