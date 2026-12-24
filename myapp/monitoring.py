"""Feed freshness and provider health for /api/health/ (IN-80).

One place that says, in words an alert can act on, whether each live source is usable right now:
the MTA's realtime train feeds, elevator outages and service alerts, and how long each bundled
schedule (buses, LIRR, Metro-North) still lasts. The cut-offs are the ones the app already uses to
decide what riders see, so "stale" here means "riders are being shown scheduled times instead".

Nothing here downloads anything: it reads what the health check and the rest of the app fetched.
"""
import logging
from datetime import datetime

from .accessibility import STALE_OUTAGES_SECONDS
from .buses import EXPIRY_WARNING_DAYS, NEW_YORK, coverage
from .planner import LIVE_CLOCK_SKEW_SECONDS, LIVE_MAX_AGE_SECONDS

log = logging.getLogger(__name__)

FRESH, STALE, DOWN, UNKNOWN = "fresh", "stale", "down", "unknown"
OK, DEGRADED = "ok", "degraded"
MONITORING_ERROR = "monitoring_error"
# Elevator outages: a step-free trip stops trusting the list after this.
ELEVATORS_STALE_SECONDS = STALE_OUTAGES_SECONDS
# Service alerts are refreshed when someone opens a page (a minute's cooldown). On the free plan a
# quiet hour is normal, so an old copy is reported but isn't by itself a problem.
ALERTS_STALE_SECONDS = 60 * 60


def feed_state(age_seconds, max_age=LIVE_MAX_AGE_SECONDS, skew=LIVE_CLOCK_SKEW_SECONDS):
    """fresh / stale / down for one realtime feed, from the age of its last copy (None: no copy could be
    read). The same window the planner accepts (planner.live_feed_is_current): a copy stamped further in
    the future than the allowed clock skew is rejected there, so it is stale here too."""
    if age_seconds is None:
        return DOWN
    return FRESH if -skew <= age_seconds <= max_age else STALE


def feeds_summary(feed_ages, max_age=LIVE_MAX_AGE_SECONDS):
    return {feed: {"age_s": age, "state": feed_state(age, max_age)} for feed, age in feed_ages.items()}


def provider_state(age_seconds, stale_after):
    """For sources this worker may not have asked yet: unknown rather than down."""
    if age_seconds is None:
        return UNKNOWN
    return FRESH if age_seconds <= stale_after else STALE


def elevators_summary():
    from . import elevators

    age = elevators.data_age_seconds()
    age = None if age is None else int(age)
    return {"age_s": age, "state": provider_state(age, ELEVATORS_STALE_SECONDS)}


def alerts_summary(now=None):
    """Age of the newest saved service alert (one database query)."""
    from django.db.models import Max
    from django.utils import timezone

    from .models import ServiceAlert

    try:
        newest = ServiceAlert.objects.aggregate(newest=Max("fetched_at"))["newest"]
    except Exception:  # noqa: BLE001 - the database check above reports the database itself
        return {"age_s": None, "state": UNKNOWN}
    if newest is None:
        return {"age_s": None, "state": UNKNOWN}
    age = max(0, int(((now or timezone.now()) - newest).total_seconds()))
    return {"age_s": age, "state": provider_state(age, ALERTS_STALE_SECONDS)}


def last_service_day(services):
    """The last day a GTFS calendar runs (YYYYMMDD), from end dates and added dates; None if none."""
    days = [s.get("end") for s in (services or {}).values() if s.get("end")]
    days += [d for s in (services or {}).values() for d in (s.get("add") or [])]
    return max(days) if days else None


def schedule_summary(name, last, today=None, loaded=True):
    return {"schedule": name, "loaded": loaded, "last_day": last, **coverage(last, today)}


def schedules(today=None):
    """Bus, LIRR and Metro-North schedule ends. Buses and the LIRR are read from the tables already loaded
    (loading them is minutes of work; `loaded: false` until then). Metro-North loads the way
    `mnr.status()` does for the health check, so the list is the same before and after a cold start;
    it is left out only when its data isn't built."""
    from . import buses, lirr, mnr

    out = []
    bus_table = buses._state.get("buses")
    out.append(schedule_summary("buses", bus_table.last if bus_table else None, today, loaded=bus_table is not None))
    lirr_table = lirr._state.get("table")
    out.append(schedule_summary("lirr", last_service_day(lirr_table.services) if lirr_table else None, today,
                                loaded=lirr_table is not None))
    mnr_table = mnr.current()
    if mnr_table is not None:
        out.append(schedule_summary("mnr", last_service_day(mnr_table.services), today))
    return out


def problems_of(feeds, elevators_info, schedule_list):
    """Short, stable codes an uptime check or a person can act on, most urgent first."""
    problems = []
    for item in schedule_list:
        if item["expired"]:
            problems.append(f"schedule_expired:{item['schedule']}")
    for feed, info in feeds.items():
        if info["state"] == DOWN:
            problems.append(f"feed_down:{feed}")
    for feed, info in feeds.items():
        if info["state"] == STALE:
            problems.append(f"feed_stale:{feed}")
    if elevators_info["state"] == STALE:
        problems.append("elevators_stale")
    for item in schedule_list:
        if item["expiring"]:
            problems.append(f"schedule_expiring:{item['schedule']}")
    for item in schedule_list:
        if not item.get("loaded", True):
            problems.append(f"schedule_not_loaded:{item['schedule']}")
    return problems


def summary(feed_ages, today=None, now=None):
    """The `monitoring` block of /api/health/. `status` is `degraded` whenever there is a problem;
    it never changes the health check's HTTP status, which stays about the database (deploy checks
    rely on that). It never raises: if a part can't be read the block says so instead of failing health."""
    try:
        return _summary(feed_ages, today, now)
    except Exception:  # noqa: BLE001 - monitoring must never take the health check down with it
        log.exception("monitoring summary failed")
        return {"status": DEGRADED, "problems": [MONITORING_ERROR],
                "checked_at": datetime.now(NEW_YORK).isoformat(timespec="seconds")}


def _summary(feed_ages, today=None, now=None):
    feeds = feeds_summary(feed_ages)
    elevators_info = elevators_summary()
    schedule_list = schedules(today)
    problems = problems_of(feeds, elevators_info, schedule_list)
    return {
        "status": DEGRADED if problems else OK,
        "problems": problems,
        "feeds": feeds,
        "elevators": elevators_info,
        "alerts": alerts_summary(now),
        "schedules": schedule_list,
        "thresholds": {"feed_stale_s": LIVE_MAX_AGE_SECONDS, "feed_clock_skew_s": LIVE_CLOCK_SKEW_SECONDS,
                       "elevators_stale_s": ELEVATORS_STALE_SECONDS, "alerts_stale_s": ALERTS_STALE_SECONDS,
                       "schedule_warning_days": EXPIRY_WARNING_DAYS},
        "checked_at": datetime.now(NEW_YORK).isoformat(timespec="seconds"),
    }
