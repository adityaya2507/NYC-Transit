"""Live bus arrivals from MTA Bus Time (SIRI StopMonitoring).

    GET /api/bus-arrivals/?stop=503094&route=Q43  -> {"minutes": [4, 12, 21], "live": true, ...}

Needs a free MTA Bus Time developer key in the MTA_BUS_TIME_KEY environment variable. Without
one the endpoint answers {"live": false} and the app keeps showing scheduled bus times. The key
stays on the server; visitors never see it. Answers are cached for 30 s per stop.
"""
from .bounded_cache import BoundedCache
from .httpfetch import MAX_FEED_BYTES, read_capped
import json
import os
import threading
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone

from django.http import JsonResponse
from django.views.decorators.http import require_GET

SIRI_STOP_URL = "https://bustime.mta.info/api/siri/stop-monitoring.json"
TIMEOUT_SECONDS = 6
CACHE_SECONDS = 30
MAX_MINUTES = 90
MAX_SHOWN = 4

# CX-16: stop -> visits, kept CACHE_SECONDS, by entries and bytes (it used to be emptied all at once past 2,000 stops,
# and kept every stop's answer until then however old).
CACHE_STOPS = 2000
CACHE_BYTES = 4 * 1024 * 1024
_cache = BoundedCache(CACHE_STOPS, CACHE_BYTES, CACHE_SECONDS)


def key():
    return os.environ.get("MTA_BUS_TIME_KEY", "").strip()


def fetch_stop(stop_id):
    params = {"key": key(), "MonitoringRef": stop_id, "version": "2", "StopMonitoringDetailLevel": "minimum"}
    request = urllib.request.Request(f"{SIRI_STOP_URL}?{urllib.parse.urlencode(params)}",
                                     headers={"User-Agent": "NYC-Transit-Hub (student project)"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(read_capped(response))


def _text(value):
    if isinstance(value, list):
        value = value[0] if value else ""
    if isinstance(value, dict):
        value = value.get("value", "")
    return str(value or "")


def _when(text):
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return None


def visits(payload):
    """SIRI JSON -> [{"route", "toward", "at" (datetime), "stops_away", "proximity"}]."""
    out = []
    deliveries = payload.get("Siri", {}).get("ServiceDelivery", {}).get("StopMonitoringDelivery", [])
    for delivery in deliveries:
        for visit in delivery.get("MonitoredStopVisit", []):
            journey = visit.get("MonitoredVehicleJourney", {})
            call = journey.get("MonitoredCall", {})
            at = _when(call.get("ExpectedArrivalTime") or call.get("ExpectedDepartureTime") or "")
            if at is None:
                continue
            extensions = call.get("Extensions", {}).get("Distances", {})
            out.append({
                "route": _text(journey.get("PublishedLineName")) or _text(journey.get("LineRef")).split("_")[-1],
                "toward": _text(journey.get("DestinationName")),
                "at": at,
                "stops_away": extensions.get("StopsFromCall"),
                "proximity": extensions.get("PresentableDistance") or call.get("ArrivalProximityText") or "",
            })
    return out


def arrivals(stop_id):
    hit = _cache.get(stop_id)
    if hit is not None:
        return hit
    found = visits(fetch_stop(stop_id))
    _cache[stop_id] = found
    return found


@require_GET
def bus_arrivals_api(request):
    stop = request.GET.get("stop", "").strip()
    route = request.GET.get("route", "").strip().upper()
    if not stop.isdigit():
        return JsonResponse({"error": "Give stop=<MTA bus stop id>."}, status=400)
    if not key():
        return JsonResponse({"live": False, "minutes": [], "reason": "no key"})
    try:
        found = arrivals(stop)
    except (OSError, ValueError):
        return JsonResponse({"live": False, "minutes": [], "reason": "Bus Time unavailable"}, status=503)
    now = datetime.now(timezone.utc)
    matching = [v for v in found if not route or v["route"].upper() == route or v["route"].upper().replace("-SBS", "+") == route]
    minutes = sorted(max(0, round((v["at"] - now).total_seconds() / 60)) for v in matching)
    minutes = [m for m in minutes if m <= MAX_MINUTES][:MAX_SHOWN]
    nearest = min(matching, key=lambda v: v["at"], default=None)
    response = JsonResponse({"live": True, "minutes": minutes, "stop": stop, "route": route,
                             "next": {"toward": nearest["toward"], "proximity": nearest["proximity"]} if nearest else None,
                             "source": "MTA Bus Time"})
    response["Cache-Control"] = "public, max-age=20"
    return response


# ---------- live bus positions (whole fleet, one fetch per 30 s for the whole site) ----------

from google.transit import gtfs_realtime_pb2  # noqa: E402

VEHICLES_URL = "https://gtfsrt.prod.obanyc.com/vehiclePositions"
SIRI_VEHICLE_URL = "https://bustime.mta.info/api/siri/vehicle-monitoring.json"
VEHICLES_CACHE_SECONDS = 30
STALE_SECONDS = 180  # a bus not heard from for 3 minutes is dropped
MAX_VEHICLES_PER_VIEW = 400
NEXT_STOPS = 5

_fleet = {"at": 0.0, "vehicles": [], "error": None}
_fleet_lock = threading.Lock()  # one fetch at a time; everyone else gets the cached fleet


def fetch_vehicle_positions():
    request = urllib.request.Request(f"{VEHICLES_URL}?{urllib.parse.urlencode({'key': key()})}",
                                     headers={"User-Agent": "NYC-Transit-Hub (student project)"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        message = gtfs_realtime_pb2.FeedMessage()
        message.ParseFromString(read_capped(response, MAX_FEED_BYTES))
    out = []
    for entity in message.entity:
        if not entity.HasField("vehicle"):
            continue
        v = entity.vehicle
        if not v.HasField("position"):
            continue
        route = v.trip.route_id.split("_")[-1] if v.trip.route_id else ""
        out.append({
            "id": v.vehicle.id or entity.id, "route": route, "dir": v.trip.direction_id if v.trip.HasField("direction_id") else None,
            "lat": round(v.position.latitude, 6), "lon": round(v.position.longitude, 6),
            "bearing": round(v.position.bearing) if v.position.HasField("bearing") else None,
            "stop": v.stop_id.split("_")[-1] if v.stop_id else None, "at": int(v.timestamp) if v.timestamp else None,
        })
    return out


def fleet():
    """Every bus's last reported position, refreshed at most every 30 s (single flight)."""
    now = time.time()
    if now - _fleet["at"] < VEHICLES_CACHE_SECONDS:
        return _fleet["vehicles"]
    with _fleet_lock:
        if time.time() - _fleet["at"] < VEHICLES_CACHE_SECONDS:  # someone else just did it
            return _fleet["vehicles"]
        try:
            _fleet["vehicles"] = fetch_vehicle_positions()
            _fleet["error"] = None
        except (OSError, ValueError) as error:
            _fleet["error"] = str(error)  # keep the last good fleet (positions age out below)
        _fleet["at"] = time.time()
    return _fleet["vehicles"]


def _bbox(text):
    try:
        w, s, e, n = (float(x) for x in text.split(","))
    except (AttributeError, ValueError):
        return None
    return (w, s, e, n) if w < e and s < n and (e - w) < 1.0 and (n - s) < 1.0 else None


@require_GET
def buses_api(request):
    """GET /api/buses/?bbox=w,s,e,n[&route=Q43] -> live buses in view (reported positions)."""
    box = _bbox(request.GET.get("bbox", ""))
    route = request.GET.get("route", "").strip().upper()
    if not box:
        return JsonResponse({"error": "Give bbox=west,south,east,north (under 1 degree)."}, status=400)
    if not key():
        return JsonResponse({"live": False, "buses": [], "reason": "no key"})
    from . import buses as schedule_module

    schedule = schedule_module.current()
    now = time.time()
    w, s, e, n = box
    found = []
    for v in fleet():
        if not (w <= v["lon"] <= e and s <= v["lat"] <= n):
            continue
        if route and v["route"].upper() != route:
            continue
        age = now - v["at"] if v["at"] else None
        if age is not None and age > STALE_SECONDS:
            continue
        stop = schedule.stops.get(v["stop"]) if schedule and v["stop"] else None
        found.append({**v, "age_s": None if age is None else round(max(0, age)), "next_stop": stop[0] if stop else None})
        if len(found) >= MAX_VEHICLES_PER_VIEW:
            break
    response = JsonResponse({"live": True, "buses": found, "fetched_at": int(_fleet["at"]), "error": _fleet["error"],
                             "source": "MTA Bus Time"})
    response["Cache-Control"] = "public, max-age=15"
    return response


def vehicle_details(vehicle_id):
    params = {"key": key(), "VehicleRef": vehicle_id, "VehicleMonitoringDetailLevel": "calls", "version": "2"}
    request = urllib.request.Request(f"{SIRI_VEHICLE_URL}?{urllib.parse.urlencode(params)}",
                                     headers={"User-Agent": "NYC-Transit-Hub (student project)"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        payload = json.loads(read_capped(response))
    deliveries = payload.get("Siri", {}).get("ServiceDelivery", {}).get("VehicleMonitoringDelivery", [])
    for delivery in deliveries:
        for activity in delivery.get("VehicleActivity", []):
            journey = activity.get("MonitoredVehicleJourney", {})
            calls = [journey.get("MonitoredCall", {})] + journey.get("OnwardCalls", {}).get("OnwardCall", [])
            stops = []
            for call in calls:
                name = _text(call.get("StopPointName"))
                at = _when(call.get("ExpectedArrivalTime") or "")
                if name and (not stops or stops[-1]["name"] != name):
                    stops.append({"name": name, "at": int(at.timestamp()) if at else None,
                                  "away": call.get("Extensions", {}).get("Distances", {}).get("PresentableDistance", "")})
            from .buses import _title

            for stop in stops:
                stop["name"] = _title(stop["name"])
            return {"route": _text(journey.get("PublishedLineName")), "toward": _title(_text(journey.get("DestinationName"))),
                    "next_stops": stops[:NEXT_STOPS], "progress": _text(journey.get("ProgressStatus"))}
    return None


DETAILS_KEPT = 1000
DETAILS_BYTES = 2 * 1024 * 1024
_details = BoundedCache(DETAILS_KEPT, DETAILS_BYTES, CACHE_SECONDS)  # CX-16: vehicle -> details, like `_cache`
_MISSING = object()


@require_GET
def bus_api(request, vehicle_id):
    """GET /api/bus/<vehicle>/ -> destination and the next stops with predicted times (cached 30 s)."""
    if not key():
        return JsonResponse({"live": False}, status=200)
    if not vehicle_id.replace("_", "").replace("-", "").replace(" ", "").isalnum() or len(vehicle_id) > 40:
        return JsonResponse({"error": "Bad vehicle id."}, status=400)
    info = _details.get(vehicle_id, _MISSING)
    if info is _MISSING:
        try:
            info = vehicle_details(vehicle_id)
        except (OSError, ValueError):
            return JsonResponse({"live": False, "error": "Bus Time unavailable"}, status=503)
        _details[vehicle_id] = info  # None (not found) is kept too, for CACHE_SECONDS
    if info is None:
        return JsonResponse({"live": True, "found": False})
    return JsonResponse({"live": True, "found": True, **info})


@require_GET
def bus_stops_api(request):
    """GET /api/bus-stops/?bbox= -> scheduled bus stops in view (with the routes that stop there)."""
    from . import buses as schedule_module

    box = _bbox(request.GET.get("bbox", ""))
    if not box or (box[2] - box[0]) > 0.06:
        return JsonResponse({"error": "Zoom in: bbox under 0.06 degrees wide.", "stops": []}, status=400)
    schedule = schedule_module.current(wait_seconds=20)
    if schedule is None:
        return JsonResponse({"stops": []}, status=503)
    w, s, e, n = box
    out = []
    for sid, (name, lat, lon) in schedule.stops.items():
        if w <= lon <= e and s <= lat <= n:
            routes = sorted({schedule.patterns[p].route for p in schedule.at_stop.get(sid, ())})
            out.append({"id": sid, "name": name, "lat": lat, "lon": lon, "routes": routes})
    response = JsonResponse({"stops": out[:600]})
    response["Cache-Control"] = "public, max-age=86400"
    return response
