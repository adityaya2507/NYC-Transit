"""Talks to the MTA: downloads live service alerts and saves them in our database."""
import itertools
import json
import threading
import urllib.request
from datetime import datetime, timezone

from django.conf import settings
from django.db import connection, transaction
from django.utils import timezone as dj_timezone

from .models import ServiceAlert
from .httpfetch import read_capped
from .singleflight import Flights

BULK_BATCH = 200  # rows per INSERT / UPDATE when saving alerts

# Change it in settings.py (MTA_ALERTS_URL) if the MTA moves the feed.
DEFAULT_ALERTS_URL = (
    "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/camsys%2Fsubway-alerts.json"
)

# Every subway line we show on the status dashboard.
SUBWAY_ROUTES = [
    "1", "2", "3", "4", "5", "6", "7",
    "A", "C", "E", "B", "D", "F", "M",
    "G", "J", "Z", "L", "N", "Q", "R", "W",
    "GS", "FS", "H", "SI",  # 42 St shuttle, Franklin shuttle, Rockaway shuttle, Staten Island
]

# The feed lists express runs as their own routes ("6X" = 6 express). Riders think of
# them as the same line, so their alerts are filed under the main line.
ROUTE_ALIASES = {"6X": "6", "7X": "7", "FX": "F"}

# Alert types that are useful to know but don't mean the trains are affected
# (e.g. "Madison Av side of station is exit only"). They show in a line's details,
# but don't change its status or put it in the headline.
INFO_ONLY_TYPES = {"Station Notice"}


def fetch_alerts_payload():
    """Download the raw JSON from the MTA (network call)."""
    url = getattr(settings, "MTA_ALERTS_URL", DEFAULT_ALERTS_URL)
    request = urllib.request.Request(url, headers={"User-Agent": "nyc-transit-class-project"})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.loads(read_capped(response))


def _text(block):
    """MTA text comes as {"translation": [{"text": ..., "language": "en"}]}; return the English one."""
    translations = (block or {}).get("translation") or []
    for item in translations:
        if str(item.get("language", "en")).startswith("en"):
            return item.get("text", "")
    return translations[0].get("text", "") if translations else ""


def _epoch(value):
    """Seconds-since-1970 (int or str) -> int, or None if missing/invalid."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _to_datetime(epoch):
    try:
        return datetime.fromtimestamp(epoch, tz=timezone.utc) if epoch is not None else None
    except (OverflowError, OSError, ValueError):
        return None


def parse_alerts(payload):
    """Turn the MTA's JSON into a simple list of dicts. Never crashes on missing fields."""
    alerts = []
    for entity in (payload or {}).get("entity", []):
        alert = entity.get("alert")
        if not alert:
            continue
        routes = sorted(
            {
                ROUTE_ALIASES.get(e["route_id"], e["route_id"])
                for e in alert.get("informed_entity", [])
                if e.get("route_id")
            }
        )
        mercury = alert.get("transit_realtime.mercury_alert") or {}
        # Stations the alert names (GTFS stop ids, without the N/S platform suffix).
        stops = sorted({
            e["stop_id"].rstrip("NS") if e["stop_id"][-1:] in ("N", "S") and len(e["stop_id"]) > 1 else e["stop_id"]
            for e in alert.get("informed_entity", []) if e.get("stop_id")
        })

        # Keep EVERY time window, not just the first one.
        periods = [
            [_epoch(p.get("start")), _epoch(p.get("end"))]
            for p in (alert.get("active_period") or [])
        ]
        starts = [st for st, _ in periods if st is not None]
        ends = [en for _, en in periods]
        start_time = _to_datetime(min(starts)) if starts else None
        # If any window is open-ended, the alert has no overall end.
        end_time = _to_datetime(max(ends)) if ends and all(e is not None for e in ends) else None

        alerts.append(
            {
                "alert_id": str(entity.get("id", "")),
                "alert_type": mercury.get("alert_type", ""),
                "header": _text(alert.get("header_text")),
                "description": _text(alert.get("description_text")),
                "routes": ",".join(routes),
                "start_time": start_time,
                "end_time": end_time,
                "periods": periods,
                "stops": stops,
            }
        )
    return alerts


@transaction.atomic
def save_alerts(parsed):
    """Store alerts; remove any the MTA no longer lists. Returns how many are stored.

    Safety: if there is nothing valid to save, we change NOTHING (an empty or broken
    feed must never erase the alerts we already have).
    """
    items = list({item["alert_id"]: item for item in parsed if item["alert_id"]}.values())
    if not items:
        return 0
    # A handful of queries whatever the number of alerts (the database can be far away:
    # one round trip per alert made a refresh take ~30 s on a hosted Postgres).
    ids = [item["alert_id"] for item in items]
    fields = sorted({k for item in items for k in item} - {"alert_id"})
    now = dj_timezone.now()
    with transaction.atomic():
        existing = {a.alert_id: a for a in ServiceAlert.objects.filter(alert_id__in=ids)}
        to_create, to_update = [], []
        for item in items:
            alert = existing.get(item["alert_id"])
            if alert is None:
                to_create.append(ServiceAlert(**item, fetched_at=now))
                continue
            changed = False
            for key in fields:
                if key in item and getattr(alert, key) != item[key]:
                    setattr(alert, key, item[key])
                    changed = True
            if changed:
                alert.fetched_at = now
                to_update.append(alert)
        ServiceAlert.objects.bulk_create(to_create, batch_size=BULK_BATCH)
        if to_update:
            ServiceAlert.objects.bulk_update(to_update, fields + ["fetched_at"], batch_size=BULK_BATCH)
        ServiceAlert.objects.exclude(alert_id__in=ids).delete()
    transaction.on_commit(forget_alerts)
    return len(items)


def sync_alerts():
    """Download + parse + save. This is what refreshes our live data."""
    parsed = parse_alerts(fetch_alerts_payload())
    if not parsed:
        raise ValueError("the MTA feed had no alerts (empty response or changed format)")
    return save_alerts(parsed)


ALERTS_CACHE_SECONDS = 20  # alerts change at most once a minute (the refresh cooldown)
_alerts_lock = threading.Lock()
_alerts_generation = 0
_alerts_cache = {"at": 0.0, "alerts": None}
_alert_reads = Flights()


class AlertSnapshot(list):
    """The rows of one shared read of the alert table, numbered (`serial`) so that no other read in this process gets
    the same number. Callers that keep answers per alert list key them on `serial`: unlike `id()`, it is never reused
    after the list is freed (BUG-113), and holding it keeps no rows alive (CX-16)."""
    __slots__ = ("serial",)


_alert_serials = itertools.count(1)


def all_alerts():
    """Every stored alert, shared between requests for a few seconds. The database may be far
    away (Neon): one round trip per page instead of several makes the Lines and Status pages
    hundreds of milliseconds faster. Saving new alerts clears it."""
    import sys
    import time as _time

    ttl = 0 if "test" in sys.argv[1:2] else ALERTS_CACHE_SECONDS  # tests change alerts between calls
    # Never publish a transaction's uncommitted rows or hide its own writes.
    if connection.in_atomic_block or (connection.connection is not None and not connection.get_autocommit()):
        return list(ServiceAlert.objects.all())

    with _alerts_lock:
        now = _time.monotonic()
        if ttl and _alerts_cache["alerts"] is not None and now - _alerts_cache["at"] <= ttl:
            return _alerts_cache["alerts"]
        generation = _alerts_generation

    def read():
        rows = AlertSnapshot(ServiceAlert.objects.all())
        rows.serial = next(_alert_serials)
        with _alerts_lock:
            # A commit during the SELECT invalidates even a still-empty cache.
            if generation == _alerts_generation and now >= _alerts_cache["at"]:
                _alerts_cache.update(alerts=rows, at=now)
        return rows

    # CX-14: readers that miss together share one SELECT. The key is the generation, so a reader that starts after
    # a save (forget_alerts) never joins a SELECT that began before its commit.
    return _alert_reads.do(generation, read)


def forget_alerts():
    global _alerts_generation
    with _alerts_lock:
        _alerts_generation += 1
        _alerts_cache.update(alerts=None, at=0.0)


def route_statuses():
    """What is happening on each line RIGHT NOW.

    {'A': {'status': 'Delays', 'alerts': 2, 'upcoming': 5, 'notices': 0}, 'Z': {...}}
    - alerts   = alerts active right now
    - upcoming = planned work that has not started yet (shown separately, not as the status)
    - notices  = station notices (entrances closed etc.): listed, but they don't change status
    """
    now = dj_timezone.now()
    blank = {"status": "Good Service", "alerts": 0, "upcoming": 0, "notices": 0}
    result = {r: dict(blank) for r in SUBWAY_ROUTES}
    for alert in all_alerts():
        if alert.is_expired(now):
            continue
        label = alert.alert_type or "Service Change"
        for route in alert.route_list:
            entry = result.setdefault(route, dict(blank))
            if label in INFO_ONLY_TYPES:
                entry["notices"] += 1
                continue
            if alert.is_upcoming(now):
                entry["upcoming"] += 1
                continue
            entry["alerts"] += 1
            # Unplanned problems (Delays...) outrank planned work in the headline status.
            if entry["alerts"] == 1 or (
                entry["status"].startswith("Planned") and not label.startswith("Planned")
            ):
                entry["status"] = label
    return result
