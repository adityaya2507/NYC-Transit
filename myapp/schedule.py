"""Scheduled vs live: matching trains in the MTA's live feed to their timetable trip.

Every live trip id starts with the trip's scheduled start time ("136700_J..N40R" = 22:47:00,
in hundredths of a minute) and carries its service date. The timetable stores, per stopping
pattern, every trip's start time by service. So a live train matches a timetable trip when the
route, direction and start time agree and the pattern stops at the station we care about. Then:

    delay at a stop = predicted time (live feed) - scheduled time (timetable)

No match (a train added on the day, a reroute, a timetable that has moved on) means "unknown",
never a guess. Matches that would mean a delay of more than MAX_PLAUSIBLE_DELAY are dropped as
mismatches too.
"""
import weakref
from bisect import bisect_left
from datetime import date, timedelta

from . import timetable
from .bounded_cache import BoundedCache, approx_size

MAX_PLAUSIBLE_DELAY = 90 * 60  # seconds; beyond this a "match" is almost certainly the wrong trip
LATE_SECONDS = 5 * 60  # the MTA's own on-time line: within 5 minutes of schedule
EARLY_SECONDS = -60

# CX-16: a day's active services, kept by entries, bytes and age. Each entry holds a weak reference to its table, so a
# table built later at the same address (`id`) never gets an older table's services, and no old table is kept alive.
SERVICES_CACHE_ENTRIES = 16
SERVICES_CACHE_BYTES = 8 * 1024 * 1024
SERVICES_CACHE_SECONDS = 26 * 3600
_services_cache = BoundedCache(SERVICES_CACHE_ENTRIES, SERVICES_CACHE_BYTES, SERVICES_CACHE_SECONDS,
                               size=lambda entry: approx_size(entry[1]))


def _services(table, day):
    key = (id(table), day)
    hit = _services_cache.get(key)
    if hit is not None and hit[0]() is table:
        return hit[1]
    services = timetable._active_services(table.services, day)
    _services_cache[key] = (weakref.ref(table), services)
    return services


def _day(start_date):
    """'20261207' -> date, or None."""
    try:
        return date(int(start_date[:4]), int(start_date[4:6]), int(start_date[6:8]))
    except (TypeError, ValueError):
        return None


def scheduled_at(route, direction, origin, start_date, station_id, table=None):
    """Epoch seconds the matched timetable trip is due at `station_id`, or None."""
    table = table or timetable.current()
    day = _day(start_date)
    if table is None or origin is None or day is None:
        return None
    services = _services(table, day)
    for i in table.by_route.get((route, direction), ()):
        p = table.patterns[i]
        j = p["index"].get(station_id)
        if j is None:
            continue
        for sid in services:
            starts = p["trips"].get(sid)
            if not starts:
                continue
            k = bisect_left(starts, origin)
            if k < len(starts) and starts[k] == origin:
                return timetable.midnight_epoch(day) + origin + p["offsets"][j]
    return None


def delay_seconds(predicted, scheduled):
    """Predicted - scheduled, or None when there's no schedule or it can't be the same trip."""
    if predicted is None or scheduled is None:
        return None
    delay = int(predicted - scheduled)
    return delay if abs(delay) <= MAX_PLAUSIBLE_DELAY else None


def label(delay):
    """'late' / 'early' / 'on_time' / None, using the MTA's 5-minute on-time line."""
    if delay is None:
        return None
    if delay >= LATE_SECONDS:
        return "late"
    if delay <= EARLY_SECONDS:
        return "early"
    return "on_time"


def departures(routes, direction, station_id, now, horizon=90 * 60, table=None):
    """Timetable departures at a station for `routes` going `direction`, from now to now+horizon:
    [{"route", "at", "toward", "origin", "date"}] (not trips that end at this station)."""
    table = table or timetable.current()
    if table is None:
        return []
    out = []
    for back in (1, 0, -1):  # trains still out from the night before, today's, then those after midnight tonight
        day, _ = timetable.service_day(_epoch_to_dt(now))
        day = day - timedelta(days=back)
        services = _services(table, day)
        midnight = timetable.midnight_epoch(day)
        for route in routes:
            for i in table.by_route.get((route, direction), ()):
                p = table.patterns[i]
                j = p["index"].get(station_id)
                if j is None or j == len(p["stops"]) - 1:
                    continue
                offset = p["offsets"][j]
                for sid in services:
                    starts = p["trips"].get(sid, ())
                    k = bisect_left(starts, now - midnight - offset)
                    while k < len(starts):
                        at = midnight + starts[k] + offset
                        if at > now + horizon:
                            break
                        out.append({"route": route, "at": at, "last": p["stops"][-1], "origin": starts[k],
                                    "date": day.strftime("%Y%m%d")})
                        k += 1
    out.sort(key=lambda d: d["at"])
    seen, unique = set(), []
    for d in out:  # identical trips can sit in two services; keep one
        key = (d["route"], d["at"], d["last"])
        if key not in seen:
            seen.add(key)
            unique.append(d)
    return unique


def _epoch_to_dt(epoch):
    from datetime import datetime, timezone

    return datetime.fromtimestamp(epoch, tz=timezone.utc)
