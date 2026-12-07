"""How reliable each line has been: built from our own record of the MTA's status feed.

Every sync (at most once a minute, and at least every 10 minutes thanks to the push-alert
cron) can write a snapshot of every line's status, no more often than SNAPSHOT_EVERY. The
share of snapshots in which a line had delays or a service change is a fair, simple measure
of how often riders met trouble on it. It isn't the MTA's own on-time performance (that
needs train-by-train data): the API says so, and reports how many snapshots it rests on.

GET /api/reliability/?days=30
"""
from datetime import timedelta

from django.http import JsonResponse
from django.utils import timezone

from .models import StatusSnapshot

SNAPSHOT_EVERY = timedelta(minutes=5)
SNAPSHOT_DAYS = 90
MIN_SNAPSHOTS = 12  # fewer than this (an hour's worth) and we don't call it a statistic
GOOD = {"Good Service"}
PLANNED_PREFIX = "Planned"


def record(statuses, now=None):
    """Save a snapshot if the last one is old enough. Returns True if one was written."""
    now = now or timezone.now()
    last = StatusSnapshot.objects.only("taken_at").first()
    if last and now - last.taken_at < SNAPSHOT_EVERY:
        return False
    StatusSnapshot.objects.create(taken_at=now, statuses={r: s.get("status", "") for r, s in statuses.items()})
    StatusSnapshot.objects.filter(taken_at__lt=now - timedelta(days=SNAPSHOT_DAYS)).delete()
    return True


def kind(status):
    if not status or status in GOOD:
        return "good"
    if status.startswith(PLANNED_PREFIX) or status in ("Planned Work", "Station Notice"):
        return "planned"
    return "bad"


def summary(days=30, now=None):
    now = now or timezone.now()
    since = now - timedelta(days=days)
    rows = list(StatusSnapshot.objects.filter(taken_at__gte=since).values_list("statuses", flat=True))
    lines = {}
    for statuses in rows:
        for route, status in statuses.items():
            entry = lines.setdefault(route, {"samples": 0, "good": 0, "planned": 0, "bad": 0})
            entry["samples"] += 1
            entry[kind(status)] += 1
    out = {}
    for route, e in lines.items():
        n = e["samples"]
        out[route] = {
            "samples": n,
            "good_share": round(e["good"] / n, 3),
            "planned_share": round(e["planned"] / n, 3),
            "problem_share": round(e["bad"] / n, 3),
        }
    first = StatusSnapshot.objects.order_by("taken_at").values_list("taken_at", flat=True).first()
    return {
        "days": days,
        "snapshots": len(rows),
        "enough": len(rows) >= MIN_SNAPSHOTS,
        "collecting_since": first.isoformat() if first else None,
        "method": "share of status snapshots (every ~5-10 min) in which the line had delays or service changes",
        "lines": out,
    }


def reliability_api(request):
    try:
        days = max(1, min(SNAPSHOT_DAYS, int(request.GET.get("days", 30))))
    except ValueError:
        days = 30
    response = JsonResponse(summary(days))
    response["Cache-Control"] = "public, max-age=300"
    return response
