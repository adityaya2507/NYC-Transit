"""Planned service changes: the MTA's alerts laid out on a calendar.

Every MTA alert lists the time windows it applies to ("active periods": often many nights
or weekends). This module turns those windows into calendar entries that can be filtered
by date, line, borough and kind of change, and answers "what will be different at this
time?" for the trip planner, so a trip for Saturday knows about Saturday's planned work.

GET /api/planned/?from=2026-12-08&to=2026-12-21&route=F&borough=Brooklyn&kind=suspended
"""
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

import json

from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpResponse, JsonResponse
from django.utils import timezone

from .models import ServiceAlert
from .mta import INFO_ONLY_TYPES, SUBWAY_ROUTES, all_alerts
from .bounded_cache import BoundedCache
from .singleflight import Flights
from .stations import catalog

NEW_YORK = ZoneInfo("America/New_York")
DEFAULT_DAYS = 14
MAX_DAYS = 62
MAX_ENTRIES = 1500
OPEN_ENDED_DAYS = 30  # an alert with no end is drawn up to this far ahead
BOROUGHS = ["Manhattan", "Brooklyn", "Queens", "Bronx", "Staten Island"]

# Kinds of change, from the MTA's alert types (e.g. "Planned - Part Suspended").
KINDS = ["suspended", "stops_skipped", "reroute", "reduced", "station", "delays", "other"]


def kind_of(alert_type):
    text = (alert_type or "").lower()
    if "suspend" in text or "no trains" in text or "no scheduled" in text:
        return "suspended"
    if "skip" in text or "bypass" in text:
        return "stops_skipped"
    if any(w in text for w in ("reroute", "express to local", "local to express", "service change", "detour", "extra transfer")):
        return "reroute"
    if "reduced" in text or "less frequent" in text or "fewer trains" in text:
        return "reduced"
    if "station" in text or "closed" in text or "elevator" in text:
        return "station"
    if "delay" in text or "slow" in text:
        return "delays"
    return "other"


@lru_cache(maxsize=1)
def _stop_index():
    """GTFS stop id -> (station id, name, borough)."""
    index = {}
    for s in catalog()["stations"]:
        for g in s["gtfs_stop_ids"]:
            index[g] = (s["id"], s["name"], s.get("borough", ""))
    return index


def _stations_of(alert):
    seen, out = set(), []
    for stop in alert.stops or []:
        hit = _stop_index().get(stop)
        if hit and hit[0] not in seen:
            seen.add(hit[0])
            out.append({"id": hit[0], "name": hit[1], "borough": hit[2]})
    return out


def _windows(alert, horizon_end):
    """[(start, end)] as aware datetimes; open ends clipped to horizon_end."""
    out = []
    for start, end in alert.periods or []:
        s = datetime.fromtimestamp(start, tz=NEW_YORK) if start else None
        e = datetime.fromtimestamp(end, tz=NEW_YORK) if end else horizon_end
        if s is None:
            s = alert.start_time.astimezone(NEW_YORK) if alert.start_time else e
        out.append((s, e))
    if not out and alert.start_time:
        out.append((alert.start_time.astimezone(NEW_YORK),
                    alert.end_time.astimezone(NEW_YORK) if alert.end_time else horizon_end))
    return out


def occurrences(start, end, route=None, borough=None, kind=None, include_now=True):
    """Calendar entries (one per alert time window) that overlap [start, end)."""
    route = (route or "").upper() or None
    entries = []
    for alert in all_alerts():
        routes = alert.route_list
        if route and route not in routes:
            continue
        if not any(r in SUBWAY_ROUTES for r in routes):
            continue
        k = kind_of(alert.alert_type)
        if kind and k != kind:
            continue
        stations = _stations_of(alert)
        boroughs = sorted({s["borough"] for s in stations if s["borough"]})
        if borough and borough not in boroughs:
            continue
        planned = (alert.alert_type or "").startswith("Planned") or alert.alert_type in INFO_ONLY_TYPES
        if not planned and not include_now:
            continue
        for s, e in _windows(alert, end + timedelta(days=OPEN_ENDED_DAYS)):
            if e <= start or s >= end:
                continue
            entries.append({
                "id": alert.alert_id,
                "type": alert.alert_type or "Service Change",
                "kind": k,
                "planned": planned,
                "header": alert.header,
                "description": alert.description,
                "routes": [r for r in routes if r in SUBWAY_ROUTES],
                "start": s.isoformat(),
                "end": e.isoformat(),
                "open_ended": e >= end + timedelta(days=OPEN_ENDED_DAYS) - timedelta(seconds=1),
                "weekend": s.weekday() >= 4 and (e - s) >= timedelta(hours=20),
                "overnight": s.hour >= 20 and (e - s) <= timedelta(hours=12),
                "stations": stations,
                "boroughs": boroughs,
            })
            if len(entries) >= MAX_ENTRIES:
                break
    entries.sort(key=lambda x: (x["start"], x["routes"][:1], x["id"]))
    return entries


UNPLANNED_HORIZON = timedelta(hours=2)  # beyond this, only planned work is assumed to still apply


def _is_planned(alert):
    return (alert.alert_type or "").startswith("Planned") or alert.alert_type in INFO_ONLY_TYPES


def statuses_at(moment, exclude_info=True):
    """{route: alert type} for alerts in effect at `moment` (a datetime). Worst kind wins."""
    rank = {"suspended": 0, "stops_skipped": 1, "reroute": 2, "reduced": 3, "delays": 3, "other": 4, "station": 5}
    best = {}
    moment = moment.astimezone(NEW_YORK)
    far = moment - timezone.now() > UNPLANNED_HORIZON
    for alert in all_alerts():
        if exclude_info and alert.alert_type in INFO_ONLY_TYPES:
            continue
        if far and not _is_planned(alert):
            continue  # a delay right now says nothing about tomorrow
        if not any(s <= moment < e for s, e in _windows(alert, moment + timedelta(days=1))):
            continue
        k = kind_of(alert.alert_type)
        for route in alert.route_list:
            if route not in best or rank[k] < rank[kind_of(best[route])]:
                best[route] = alert.alert_type or "Service Change"
    return best


SUSPENDED = "suspended"
PART_WORDS = ("part",)  # "Part Suspended", "Planned - Part Suspended": only some stations, never the whole line


def suspensions_at(moment):
    """What a trip at `moment` (a datetime) has to go around (CL-28).

    {"segments": {route: frozenset(station ids)}, "lines": {route}, "shuttles": {route: frozenset(station ids)},
     "alerts": [{"id", "type", "routes", "stations", "shuttle"}]}.
    `shuttles` (CL-38): the closed stations of each suspension whose alert says free shuttle buses run there
    (shuttles.offers_shuttle); the planner can ride a shuttle bus across them.
    A suspension that names stations closes those stations on its lines: no boarding, getting off or riding
    through them. One that names none closes the whole line, unless its type says it's only part of it (then
    we can't tell where, and the trip just shows the alert, as before). Beyond UNPLANNED_HORIZON only planned
    work counts, as in statuses_at. Stations the MTA names at both ends of a suspension may still have trains
    turning there; they are closed too, which costs a longer trip at worst, never a wait for a train that
    doesn't come. Stops we can't place are ignored; if none can be placed, nothing is closed and
    the alert only shows on the card. Directions aren't told apart (the stored alert keeps no N/S suffix)."""
    moment = moment.astimezone(NEW_YORK)
    far = moment - timezone.now() > UNPLANNED_HORIZON
    from .shuttles import offers_shuttle

    segments, lines, shuttles, alerts = {}, set(), {}, []
    for alert in all_alerts():
        if kind_of(alert.alert_type) != SUSPENDED:
            continue
        if far and not _is_planned(alert):
            continue
        if not any(s <= moment < e for s, e in _windows(alert, moment + timedelta(days=1))):
            continue
        routes = [r for r in alert.route_list if r in SUBWAY_ROUTES]
        stations = [st["id"] for st in _stations_of(alert)]
        shuttle = bool(stations) and offers_shuttle(alert)
        if stations:
            for route in routes:
                segments[route] = segments.get(route, frozenset()) | frozenset(stations)
                if shuttle:
                    shuttles[route] = shuttles.get(route, frozenset()) | frozenset(stations)
        elif alert.stops:
            continue  # it names stops we can't place (CL-28b): never close a whole line on a data mismatch
        elif not any(w in (alert.alert_type or "").lower() for w in PART_WORDS):
            lines.update(routes)
        else:
            continue
        alerts.append({"id": alert.alert_id, "type": alert.alert_type, "routes": routes, "stations": stations,
                       "shuttle": shuttle})
    return {"segments": segments, "lines": lines, "shuttles": shuttles, "alerts": alerts}


def suspensions_for_trip(depart, arrive_by):
    """suspensions_at for the trip's time (now when neither is given). Empty if the alerts can't be read."""
    try:
        return suspensions_at(depart or arrive_by or timezone.now())
    except Exception:
        return {"segments": {}, "lines": set(), "shuttles": {}, "alerts": []}


def affecting(routes, start, end):
    """Alerts that apply to any of `routes` at some time in [start, end] (for one trip)."""
    hits = []
    far = start - timezone.now() > UNPLANNED_HORIZON
    for entry in occurrences(start, end + timedelta(seconds=1), include_now=not far):
        if set(entry["routes"]) & set(routes):
            hits.append({**{k: entry[k] for k in ("id", "type", "kind", "header", "routes", "start", "end")},
                         "stations": [st["id"] for st in entry["stations"]]})
    seen, out = set(), []
    for h in hits:
        if h["id"] not in seen:
            seen.add(h["id"])
            out.append(h)
    return out


def _date(value, default):
    try:
        return date.fromisoformat(value)
    except (TypeError, ValueError):
        return default


def planned_api(request):
    """GET /api/planned/ -> calendar entries in a date range, with per-day counts."""
    from .views import refresh_if_stale

    warning = refresh_if_stale()
    # The same question asked again before the alerts change gets the same answer, without
    # recomputing every alert's time windows (the calendar asks this on every visit).
    alerts = all_alerts()
    # BUG-113: keyed on the alert read's serial, never on `id(alerts)`, which a later list can reuse once the alert
    # cache refreshes. Holding the serial keeps no alert rows alive (CX-16). A plain list (inside a transaction) has
    # no serial and isn't kept.
    serial = getattr(alerts, "serial", None)
    key = (request.GET.urlencode(), serial, timezone.now().astimezone(NEW_YORK).date(), warning)
    body = _answers.get(key) if serial is not None else None
    if body is None:
        def build():
            fresh = _planned_body(request, warning)
            _answers[key] = fresh
            return fresh
        if serial is None:
            body = _planned_body(request, warning)  # each transaction may see its own rows: never shared
        else:
            body = _flights.do(key, build)  # CX-14: the same question asked together is answered once
    response = HttpResponse(body, content_type="application/json")
    response["Cache-Control"] = "public, max-age=60"
    return response


# CX-16: answers kept by entries, bytes and age. The key holds the raw query string, so any number of distinct keys can
# arrive; the byte budget counts each answer's body.
ANSWERS_KEPT = 64
ANSWERS_BYTES = 4 * 1024 * 1024
ANSWERS_SECONDS = 10 * 60
_answers = BoundedCache(ANSWERS_KEPT, ANSWERS_BYTES, ANSWERS_SECONDS)
_flights = Flights()


def _planned_body(request, warning):
    today = timezone.now().astimezone(NEW_YORK).date()
    first = _date(request.GET.get("from"), today)
    last = _date(request.GET.get("to"), first + timedelta(days=DEFAULT_DAYS - 1))
    if last < first:
        first, last = last, first
    last = min(last, first + timedelta(days=MAX_DAYS - 1))
    start = datetime.combine(first, time.min, tzinfo=NEW_YORK)
    end = datetime.combine(last + timedelta(days=1), time.min, tzinfo=NEW_YORK)
    borough = request.GET.get("borough") or None
    if borough and borough not in BOROUGHS:
        borough = None
    kind = request.GET.get("kind") or None
    if kind and kind not in KINDS:
        kind = None
    entries = occurrences(start, end, route=request.GET.get("route"), borough=borough, kind=kind,
                          include_now=request.GET.get("planned_only") not in ("1", "true"))
    days = {}
    d = first
    while d <= last:
        days[d.isoformat()] = {"count": 0, "routes": []}
        d += timedelta(days=1)
    for e in entries:
        s = max(datetime.fromisoformat(e["start"]), start)
        f = min(datetime.fromisoformat(e["end"]), end)
        d = s.date()
        while datetime.combine(d, time.min, tzinfo=NEW_YORK) < f and d <= last:
            day = days.get(d.isoformat())
            if day is not None:
                day["count"] += 1
                for r in e["routes"]:
                    if r not in day["routes"]:
                        day["routes"].append(r)
            d += timedelta(days=1)
    return json.dumps({
        "from": first.isoformat(), "to": last.isoformat(), "warning": warning,
        "count": len(entries), "entries": entries, "days": days,
        "boroughs": BOROUGHS, "kinds": KINDS,
        "source": "MTA service alerts (their time windows), refreshed at most once a minute",
    }, cls=DjangoJSONEncoder)


# ---------- the trip planner ----------

FUTURE_AFTER = timedelta(minutes=30)  # trips further ahead than this use the alerts in effect then


def problems_for_trip(depart, arrive_by, current):
    """Line problems to plan with: right now for trips leaving now, the scheduled ones for later trips."""
    moment = depart or arrive_by
    if moment is None or abs(moment - timezone.now()) < FUTURE_AFTER:
        return current
    try:
        return statuses_at(moment)
    except Exception:
        return current


IMPACT_ORDER = ["your_stops", "line", "elsewhere"]
SERIOUS_KINDS = {"suspended", "stops_skipped", "reroute"}


def journey_impact(hit, rides):
    """Does an alert touch this journey? "your_stops": it names a station you board, pass or leave
    at on that line; "elsewhere": it names stations on your line, none of them yours; "line": it
    names no stations (the whole line, or we can't tell)."""
    named = set(hit.get("stations") or [])
    if not named:
        return "line"
    for leg in rides:
        if leg.get("route") not in hit.get("routes", []):
            continue
        mine = {s.get("id") for s in leg.get("stops", [])} | {leg.get("from", {}).get("id"), leg.get("to", {}).get("id")}
        if named & mine:
            return "your_stops"
    return "elsewhere"


def annotate_trip(result):
    """Add "planned_work" to each option: alerts in effect on its lines while you'd ride them."""
    for option in (result or {}).get("options", []):
        rides = [leg for leg in option.get("legs", []) if leg.get("kind") == "ride"]
        if not rides:
            continue
        try:
            if all("depart" in leg for leg in rides):
                start = datetime.fromtimestamp(rides[0]["depart"], tz=NEW_YORK)
                end = datetime.fromtimestamp(rides[-1]["arrive"], tz=NEW_YORK)
            else:
                start = timezone.now()
                end = start + timedelta(minutes=option.get("minutes") or 30)
            hits = [h for h in affecting({leg["route"] for leg in rides}, start, end) if h["kind"] != "station"]
            for h in hits:
                h["affects"] = journey_impact(h, rides)
            hits.sort(key=lambda h: IMPACT_ORDER.index(h["affects"]))
            option["planned_work"] = hits[:5]
            option["disrupted_stops"] = any(h["affects"] == "your_stops" and h["kind"] in SERIOUS_KINDS for h in hits)
        except Exception:
            option["planned_work"] = []
    return result
