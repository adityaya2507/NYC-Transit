"""How reliable each line has been: built from our own record of the MTA's feeds.

Every sync (at most once a minute, and at least every 10 minutes thanks to the push-alert
cron) can write a snapshot of every line's status, no more often than SNAPSHOT_EVERY. From
those snapshots we work out, per line and for the whole network:

- problem share: the share of snapshots in which the line had delays or a service change,
- disruptions: runs of consecutive problem snapshots, how many and how long they lasted,
- a time series (by hour or by day) for charts,
- observed waits: each snapshot also stores, per line, the median gap between the trains
  the live feeds predicted at the line's busiest station. Half the gap is the average wait
  for someone who turns up at a random time.

None of this is the MTA's own on-time performance (that needs train-by-train data). The API
says what each number measures, how many observations it rests on, and returns
"enough": false instead of a number until there are enough of them.

GET /api/reliability/?days=30            network + every line
GET /api/reliability/?days=7&route=F     adds the F's disruption list and series
"""
import statistics
import time
from datetime import timedelta

from django.http import JsonResponse
from django.utils import timezone

from .models import StatusSnapshot

SNAPSHOT_EVERY = timedelta(minutes=5)
SNAPSHOT_DAYS = 90
MIN_SNAPSHOTS = 12  # fewer than this (an hour's worth) and we don't call it a statistic
MIN_HEADWAY_SAMPLES = 12
MIN_SERIES_SNAPSHOTS = 3  # a chart point needs at least this many snapshots behind it
GAP_BREAKS_EPISODE = timedelta(minutes=30)  # no snapshots for this long: we don't know, so an episode ends
GOOD = {"Good Service"}
PLANNED_PREFIX = "Planned"
HEADWAY_KEY = "_headway"  # stored inside the snapshot's JSON next to the statuses
FEED_FRESH_SECONDS = 120
HEADWAY_WINDOW_SECONDS = 60 * 60
MIN_TRAINS_FOR_HEADWAY = 3


def _observed_headways(now_epoch=None):
    """{route: median seconds between predicted trains at its busiest platform}, from feeds already
    downloaded in the last two minutes (never downloads anything itself)."""
    from . import arrivals

    now_epoch = now_epoch or time.time()
    per_route = {}
    for feed, (fetched, data) in list(arrivals._cache.items()):
        if now_epoch - fetched > FEED_FRESH_SECONDS or feed == arrivals.LIRR_FEED:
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


def record(statuses, now=None, headways=None):
    """Save a snapshot if the last one is old enough. Returns True if one was written."""
    now = now or timezone.now()
    last = StatusSnapshot.objects.only("taken_at").first()
    if last and now - last.taken_at < SNAPSHOT_EVERY:
        return False
    data = {r: s.get("status", "") for r, s in statuses.items()}
    try:
        gaps = headways if headways is not None else _observed_headways()
    except Exception:  # live feeds are a bonus here
        gaps = {}
    if gaps:
        data[HEADWAY_KEY] = gaps
    StatusSnapshot.objects.create(taken_at=now, statuses=data)
    StatusSnapshot.objects.filter(taken_at__lt=now - timedelta(days=SNAPSHOT_DAYS)).delete()
    return True


def kind(status):
    if not status or status in GOOD:
        return "good"
    if status.startswith(PLANNED_PREFIX) or status in ("Planned Work", "Station Notice"):
        return "planned"
    return "bad"


def _rows(since):
    return list(StatusSnapshot.objects.filter(taken_at__gte=since).order_by("taken_at").values_list("taken_at", "statuses"))


def _episodes(rows, route):
    """Runs of consecutive 'bad' snapshots for one line: [(start, end, status)]."""
    episodes, current = [], None
    previous_time = None
    for taken, statuses in rows:
        if route not in statuses:
            previous_time = taken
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


def summary(days=30, now=None, route=None, bucket=None):
    now = now or timezone.now()
    since = now - timedelta(days=days)
    rows = _rows(since)
    lines, waits = {}, {}
    for _, statuses in rows:
        for r, status in statuses.items():
            if r == HEADWAY_KEY:
                for wr, gap in (status or {}).items():
                    waits.setdefault(wr, []).append(gap)
                continue
            entry = lines.setdefault(r, {"samples": 0, "good": 0, "planned": 0, "bad": 0})
            entry["samples"] += 1
            entry[kind(status)] += 1
    out = {}
    for r, e in lines.items():
        n = e["samples"]
        eps = _episodes(rows, r)
        durations = [_minutes(en - st) for st, en, _ in eps]
        gaps = waits.get(r, [])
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
        }
    first = StatusSnapshot.objects.order_by("taken_at").values_list("taken_at", flat=True).first()
    network = None
    if rows:
        shares = [sum(1 for r, s in st.items() if r != HEADWAY_KEY and kind(s) == "bad") / max(1, sum(1 for r in st if r != HEADWAY_KEY)) for _, st in rows]
        all_eps = sum(v["disruptions"] for v in out.values())
        network = {
            "problem_share": round(statistics.mean(shares), 3),
            "lines_affected_avg": round(statistics.mean(sum(1 for r, s in st.items() if r != HEADWAY_KEY and kind(s) == "bad") for _, st in rows), 1),
            "disruptions": all_eps,
        }
    result = {
        "days": days,
        "snapshots": len(rows),
        "enough": len(rows) >= MIN_SNAPSHOTS,
        "collecting_since": first.isoformat() if first else None,
        "covered_hours": round((rows[-1][0] - rows[0][0]).total_seconds() / 3600, 1) if len(rows) > 1 else 0,
        "method": "share of status snapshots (every ~5-10 min) in which the line had delays or service changes",
        "wait_method": "half the median gap between predicted trains at each line's busiest platform, from the live feeds at each snapshot",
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
    """[{"t": iso start of bucket, "n": snapshots, "network": share, "line": share}] for charts.
    Buckets with too few snapshots get null values (a gap, not a guess)."""
    from zoneinfo import ZoneInfo

    tz = ZoneInfo("America/New_York")
    buckets = {}
    for taken, statuses in rows:
        local = taken.astimezone(tz)
        key = local.replace(minute=0, second=0, microsecond=0) if bucket == "hour" else local.replace(hour=0, minute=0, second=0, microsecond=0)
        b = buckets.setdefault(key, {"n": 0, "bad": 0, "lines": 0, "line_bad": 0, "line_n": 0, "waits": []})
        b["n"] += 1
        for r, s in statuses.items():
            if r == HEADWAY_KEY:
                if route and route in (s or {}):
                    b["waits"].append(s[route])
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
        point = {"t": key.isoformat(), "n": b["n"], "network": round(b["bad"] / b["lines"], 3) if ok and b["lines"] else None}
        if route:
            point["line"] = round(b["line_bad"] / b["line_n"], 3) if ok and b["line_n"] else None
            point["wait"] = round(statistics.mean(b["waits"]) / 2 / 60, 1) if len(b["waits"]) >= MIN_SERIES_SNAPSHOTS else None
        out.append(point)
    return out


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
