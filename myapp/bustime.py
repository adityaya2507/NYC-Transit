"""Live bus arrivals from MTA Bus Time (SIRI StopMonitoring).

    GET /api/bus-arrivals/?stop=503094&route=Q43  -> {"minutes": [4, 12, 21], "live": true, ...}

Needs a free MTA Bus Time developer key in the MTA_BUS_TIME_KEY environment variable. Without
one the endpoint answers {"live": false} and the app keeps showing scheduled bus times. The key
stays on the server; visitors never see it. Answers are cached for 30 s per stop.
"""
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

_cache = {}  # stop -> (saved at, visits)
_lock = threading.Lock()


def key():
    return os.environ.get("MTA_BUS_TIME_KEY", "").strip()


def fetch_stop(stop_id):
    params = {"key": key(), "MonitoringRef": stop_id, "version": "2", "StopMonitoringDetailLevel": "minimum"}
    request = urllib.request.Request(f"{SIRI_STOP_URL}?{urllib.parse.urlencode(params)}",
                                     headers={"User-Agent": "NYC-Transit-Hub (student project)"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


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
    now = time.time()
    with _lock:
        hit = _cache.get(stop_id)
    if hit and now - hit[0] < CACHE_SECONDS:
        return hit[1]
    found = visits(fetch_stop(stop_id))
    with _lock:
        _cache[stop_id] = (now, found)
        if len(_cache) > 2000:
            _cache.clear()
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
