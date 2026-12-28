"""Citi Bike docks near a point, from Citi Bike's public GBFS feeds (IN-09).

Data: Citi Bike's General Bikeshare Feed Specification feeds, published by Lyft Bikes and Scooters
(the operator) under its Data License Agreement (https://ride.citibikenyc.com/data-sharing-policy):
a royalty-free licence to use and redistribute the data in a product, without implying endorsement
and without using the Citi Bike marks as our own. No key needed. See docs/licensing.md.

Two feeds:
- station_information: where each dock is and how many docks it has (changes rarely, cached 6 h);
- station_status: bikes, e-bikes and free docks now, and whether the station is renting and
  returning (cached STATUS_CACHE_SECONDS; GBFS says it is at most 5 minutes behind).

We never guess availability. A station whose own report is older than STALE_SECONDS is marked
`stale` and shows no counts. If the status feed can't be reached, the answer says so (`ok: false`)
and lists docks without counts, never as if they had bikes.
"""
import json
import logging
import math
import threading
import time
import urllib.request

from django.conf import settings
from django.http import JsonResponse
from django.views.decorators.http import require_GET

GBFS_BASE = "https://gbfs.citibikenyc.com/gbfs/en/"
INFO_URL = GBFS_BASE + "station_information.json"
STATUS_URL = GBFS_BASE + "station_status.json"
LICENSE_URL = "https://ride.citibikenyc.com/data-sharing-policy"
ATTRIBUTION = "Station data: Citi Bike (Lyft Bikes and Scooters), under its Data License Agreement"
USER_AGENT = "nyc-transit-class-project"
FETCH_TIMEOUT_SECONDS = 10
INFO_CACHE_SECONDS = 6 * 3600
STATUS_CACHE_SECONDS = 60
STALE_SECONDS = 15 * 60  # a station that hasn't reported for this long: counts not shown
CLOCK_SKEW_SECONDS = 60  # a report this far in the future is clock skew; further ahead, it isn't trusted (Copilot #114)
DEFAULT_RADIUS_M = 600
MAX_RADIUS_M = 2000
MAX_RESULTS = 10  # the nearest docks (trip planning, IN-09 stage 2)
MAP_MAX_RESULTS = 250  # the map layer asks for every dock in its view (Midtown at zoom 15 holds several dozen)
EARTH_M = 6_371_000
RETRY_AFTER_FAILURE_SECONDS = 60  # after a failed fetch, don't try that feed again for this long (Account 3, #28)
PUBLIC_ERROR = "Citi Bike data is unavailable right now."  # the detail goes to the log, never to the page

log = logging.getLogger(__name__)
_cache = {"info": None, "info_at": 0.0, "info_failed_at": 0.0,
          "status": None, "status_at": 0.0, "status_error": None, "status_failed_at": 0.0}
# One fetch per feed at a time: with 8 threads in production, an outage must not tie them all up waiting.
_info_lock = threading.Lock()
_status_lock = threading.Lock()


class Unavailable(Exception):
    """No station list, and none can be fetched right now."""


def _get(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=FETCH_TIMEOUT_SECONDS) as response:
        return json.load(response)


def _station_id(value):
    """The station's id as a string, or None when it can't be one: blank or whitespace, or not a string or a
    whole number (a list, a dict, True, a float). Both feeds use this, so they agree (Codex, #28 at 4300088)."""
    if isinstance(value, bool) or not isinstance(value, (str, int)):
        return None
    sid = str(value)
    return sid if sid.strip() else None


def _capacity(value):
    """A dock's capacity as a whole number, or None (unknown) when it isn't one: NaN or ±Infinity (json.load
    accepts both, and they would make the answer invalid JSON), a negative or fractional number, True, a
    string or a list (Account 3, #28 at 4a846f9)."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if isinstance(value, float) and not (math.isfinite(value) and value.is_integer()):
        return None
    return int(value) if value >= 0 else None


def _parse_info(raw):
    stations = {}
    for s in raw.get("data", {}).get("stations", []):
        try:
            sid, lat, lon = _station_id(s["station_id"]), float(s["lat"]), float(s["lon"])
        except (KeyError, TypeError, ValueError):
            continue  # one bad record (no id, no position, not a record) never hides the rest
        if sid is not None and math.isfinite(lat) and math.isfinite(lon):
            name = s.get("name")
            stations[sid] = {"name": name if isinstance(name, str) else "", "lat": lat, "lon": lon, "capacity": _capacity(s.get("capacity"))}
    if not stations:  # an empty list is a failed fetch, not "no docks in New York" for six hours (Account 3, #28)
        raise ValueError("station_information has no usable stations")
    return stations


def _stations():
    """{station_id: {name, lat, lon, capacity}} from station_information (cached). Raises Unavailable when there
    is no list and fetching one failed, recently failed, or is under way in another request."""
    now = time.time()
    if _cache["info"] is not None and now - _cache["info_at"] <= INFO_CACHE_SECONDS:
        return _cache["info"]
    if now - _cache["info_failed_at"] < RETRY_AFTER_FAILURE_SECONDS or not _info_lock.acquire(blocking=False):
        if _cache["info"] is None:
            raise Unavailable()
        return _cache["info"]  # keep the last list
    try:
        if _cache["info"] is None or time.time() - _cache["info_at"] > INFO_CACHE_SECONDS:
            try:
                _cache["info"] = _parse_info(_get(getattr(settings, "CITIBIKE_INFO_URL", INFO_URL)))
                _cache["info_at"], _cache["info_failed_at"] = time.time(), 0.0
            except Exception as error:  # noqa: BLE001 - keep the last list if we have one
                _cache["info_failed_at"] = time.time()
                log.warning("Citi Bike station_information fetch failed: %s", error)
                if _cache["info"] is None:
                    raise Unavailable() from error
    finally:
        _info_lock.release()
    return _cache["info"]


def _parse_status(raw):
    """{station_id: status} from station_status. A list with no usable station is a failed fetch: it must not
    wipe the last counts or look fresh (Codex, #28 re-review at 66c7945). A station reporting zero bikes is fine."""
    statuses = {}
    for s in raw.get("data", {}).get("stations", []):
        sid = _station_id(s.get("station_id")) if isinstance(s, dict) else None
        if sid is not None:
            statuses[sid] = s
    if not statuses:
        raise ValueError("station_status has no usable stations")
    return statuses


def _status():
    """({station_id: status}, error or None) from station_status (cached briefly)."""
    now = time.time()
    due = _cache["status"] is None or now - _cache["status_at"] > STATUS_CACHE_SECONDS
    if due and now - _cache["status_failed_at"] >= RETRY_AFTER_FAILURE_SECONDS and _status_lock.acquire(blocking=False):
        try:  # another request already fetching, or a recent failure: use what we have
            fresh = _parse_status(_get(getattr(settings, "CITIBIKE_STATUS_URL", STATUS_URL)))
            _cache["status"] = fresh  # only a usable list replaces the last one
            _cache["status_at"], _cache["status_error"], _cache["status_failed_at"] = time.time(), None, 0.0
        except Exception as error:  # noqa: BLE001
            log.warning("Citi Bike station_status fetch failed: %s", error)
            _cache["status_error"], _cache["status_failed_at"] = PUBLIC_ERROR, time.time()
        finally:
            _status_lock.release()
    # Old counts are worse than none: drop them once they're past the stale limit.
    if _cache["status"] is not None and time.time() - _cache["status_at"] > STALE_SECONDS:
        _cache["status"] = None
    return _cache["status"] or {}, _cache["status_error"]


def metres(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_M * math.asin(math.sqrt(h))


def _ebikes(status):
    """E-bikes available, only when the feed says so (num_ebikes_available); otherwise None, not a guess."""
    value = status.get("num_ebikes_available")
    return _count(value) if isinstance(value, (int, float)) else None


def _count(value):
    """A bike or dock count; a negative one is malformed, so the dock shows without counts (Account 3, #28)."""
    n = int(value or 0)
    if n < 0:
        raise ValueError("negative count")
    return n


def describe(station_id, info, status, now):
    """One dock for the API: counts only when the station is installed, reporting and fresh."""
    out = {"id": station_id, "name": info["name"], "lat": info["lat"], "lon": info["lon"], "capacity": info.get("capacity")}
    if not status:
        return {**out, "known": False, "reason": "no_status"}
    reported = status.get("last_reported")
    usable = isinstance(reported, (int, float)) and not isinstance(reported, bool) and math.isfinite(reported) and reported > 0
    age = max(0, int(now - reported)) if usable else None
    if usable and reported - now > CLOCK_SKEW_SECONDS:  # a report from the future: the dock's clock is wrong
        return {**out, "known": False, "reason": "stale", "age_seconds": None, "ahead_seconds": int(reported - now)}
    if not status.get("is_installed", 1):
        return {**out, "known": False, "reason": "not_installed"}
    if age is None or age > STALE_SECONDS:
        return {**out, "known": False, "reason": "stale", "age_seconds": age}
    bikes = _count(status.get("num_bikes_available"))
    ebikes = _ebikes(status)
    return {**out, "known": True, "age_seconds": age,
            "renting": bool(status.get("is_renting", 1)), "returning": bool(status.get("is_returning", 1)),
            "bikes": bikes, "ebikes": ebikes, "classic": None if ebikes is None else max(0, bikes - ebikes),
            "docks": _count(status.get("num_docks_available"))}


def _describe_safely(station_id, info, status, now):
    """describe(), but a malformed status record (say a non-numeric bike count) shows that dock without counts
    instead of failing the whole answer (Account 3, #28)."""
    try:
        return describe(station_id, info, status, now)
    except (TypeError, ValueError, OverflowError):
        log.warning("Citi Bike: malformed status for station %s", station_id)
        out = {"id": station_id, "name": info["name"], "lat": info["lat"], "lon": info["lon"], "capacity": info.get("capacity")}
        return {**out, "known": False, "reason": "no_status"}


def near(point, radius_m=DEFAULT_RADIUS_M, limit=MAX_RESULTS, now=None):
    """Docks within radius_m of point, nearest first, with live counts where they're trustworthy."""
    now = now or time.time()
    stations = _stations()
    statuses, error = _status()
    found = []
    for sid, info in stations.items():
        d = metres(point, (info["lat"], info["lon"]))
        if d <= radius_m:
            found.append((d, sid, info))
    found.sort(key=lambda x: x[0])
    docks = [{**_describe_safely(sid, info, statuses.get(sid), now), "metres": round(d)} for d, sid, info in found[:limit]]
    return {"ok": error is None and bool(statuses), "error": error, "stations": docks,
            "attribution": ATTRIBUTION, "license_url": LICENSE_URL}


def status():
    """For /api/health/."""
    return {"stations": len(_cache["info"] or {}), "status_age_seconds": int(time.time() - _cache["status_at"]) if _cache["status_at"] else None,
            "error": _cache["status_error"]}


def reset():
    _cache.update(info=None, info_at=0.0, info_failed_at=0.0, status=None, status_at=0.0, status_error=None,
                  status_failed_at=0.0)


def _float(value):
    try:
        x = float(value)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


NYC_BOX = (40.45, -74.30, 40.95, -73.65)  # lat/lon box the app serves (Citi Bike also runs in Jersey City)


@require_GET
def citibike_api(request):
    """GET /api/citibike/?lat=&lon=&radius=&limit= -> nearest Citi Bike docks with bikes, e-bikes and docks."""
    lat, lon = _float(request.GET.get("lat")), _float(request.GET.get("lon"))
    if lat is None or lon is None or not (NYC_BOX[0] <= lat <= NYC_BOX[2] and NYC_BOX[1] <= lon <= NYC_BOX[3]):
        return JsonResponse({"error": "lat and lon inside New York City are required."}, status=400)
    radius = _float(request.GET.get("radius")) or DEFAULT_RADIUS_M
    radius = max(50, min(MAX_RADIUS_M, radius))
    # limit=: how many docks (the map asks for its whole view, up to MAP_MAX_RESULTS; default the nearest 10)
    limit = int(max(1, min(MAP_MAX_RESULTS, _float(request.GET.get("limit")) or MAX_RESULTS)))
    try:
        result = near((lat, lon), radius, limit=limit)
    except Exception as error:  # noqa: BLE001 - station list unreachable and none cached
        if not isinstance(error, Unavailable):
            log.exception("Citi Bike answer failed")
        return JsonResponse({"ok": False, "error": PUBLIC_ERROR, "stations": [],
                             "attribution": ATTRIBUTION, "license_url": LICENSE_URL}, status=503)
    response = JsonResponse(result)
    response["Cache-Control"] = f"public, max-age={STATUS_CACHE_SECONDS}"
    return response
