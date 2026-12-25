"""What's here and what's nearby, for street navigation.

  GET /api/reverse/?lat=40.69&lon=-73.98       -> the address (or named place) at a point
  GET /api/nearby/?lat=40.69&lon=-73.98&kind=cafe -> places of one kind within a short walk

Free services, no key:
- Reverse geocoding: NYC GeoSearch (NYC Planning's own address index, best for NYC
  addresses), falling back to Photon (OpenStreetMap) when it has nothing or is down.
- Nearby places: the public Overpass API (OpenStreetMap). Its usage policy asks for
  modest use (well under 10,000 queries a day) and no heavy queries, so we search a small
  radius, round the point so neighbours share answers, cache for an hour, allow at most
  one query to start every 1.1 s from the whole server and rate-limit each visitor.
Only the point is sent, never anything about the user.
"""
import json
import math
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict

from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from .geocode import NYC_BBOX, USER_AGENT, _nice, client_ip_bucket
from .httpfetch import read_capped

GEOSEARCH_REVERSE_URL = "https://geosearch.planninglabs.nyc/v2/reverse"
PHOTON_REVERSE_URL = "https://photon.komoot.io/reverse"
OVERPASS_URL = "https://overpass-api.de/api/interpreter"
TIMEOUT_SECONDS = 8
REVERSE_DECIMALS = 4  # ~10 m: points this close share an answer
NEARBY_DECIMALS = 3  # ~100 m
NEARBY_RADIUS_M = 700  # about a 9-minute walk
MAX_NEARBY = 25
CACHE_SIZE = 2000
REVERSE_CACHE_SECONDS = 7 * 24 * 3600
NEARBY_CACHE_SECONDS = 3600
OVERPASS_GAP_SECONDS = 1.1
OVERPASS_MAX_WAIT_SECONDS = 5
RATE_LIMIT = 30  # per visitor per minute, each endpoint
RATE_WINDOW_SECONDS = 60
MAX_REVERSE_KM = 0.25  # an address further than this from the point isn't "here"

# kind -> Overpass tag filters (OpenStreetMap tags)
KINDS = {
    "subway": ['node["railway"="subway_entrance"]'],
    "cafe": ['nwr["amenity"="cafe"]'],
    "restaurant": ['nwr["amenity"~"^(restaurant|fast_food)$"]'],
    "grocery": ['nwr["shop"~"^(supermarket|convenience|greengrocer|grocery)$"]'],
    "pharmacy": ['nwr["amenity"="pharmacy"]', 'nwr["shop"="chemist"]'],
    "park": ['nwr["leisure"~"^(park|playground|garden)$"]["name"]'],
    "atm": ['nwr["amenity"~"^(atm|bank)$"]'],
    "restroom": ['nwr["amenity"="toilets"]'],
}

_answers = OrderedDict()  # key -> (saved at, value)
_lock = threading.Lock()
_overpass_last = [0.0]


def _get(url, data=None):
    request = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(read_capped(response))


def _km(a, b):
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1]) * math.cos(math.radians(a[0]))
    return 6371 * math.hypot(dlat, dlon)


def _remember(key, seconds, make):
    hit = _answers.get(key)
    if hit and time.time() - hit[0] < seconds:
        _answers.move_to_end(key)
        return hit[1]
    value = make()
    _answers[key] = (time.time(), value)
    while len(_answers) > CACHE_SIZE:
        _answers.popitem(last=False)
    return value


def _over_limit(request, name):
    bucket = f"{name}:{client_ip_bucket(request)}:{int(time.time() // RATE_WINDOW_SECONDS)}"
    count = cache.get(bucket, 0) + 1
    cache.set(bucket, count, RATE_WINDOW_SECONDS)
    return count > RATE_LIMIT


def parse_point(request):
    """(lat, lon) inside NYC, or None."""
    try:
        lat, lon = float(request.GET["lat"]), float(request.GET["lon"])
    except (KeyError, ValueError):
        return None
    west, south, east, north = NYC_BBOX
    return (lat, lon) if south <= lat <= north and west <= lon <= east and math.isfinite(lat + lon) else None


# ---------- reverse geocoding ----------

def fetch_geosearch_reverse(point):
    params = {"point.lat": point[0], "point.lon": point[1], "size": 1}
    return _get(f"{GEOSEARCH_REVERSE_URL}?{urllib.parse.urlencode(params)}")


def fetch_photon_reverse(point):
    return _get(f"{PHOTON_REVERSE_URL}?{urllib.parse.urlencode({'lat': point[0], 'lon': point[1], 'limit': 1})}")


def _first(payload, point, read):
    for feature in payload.get("features", []):
        lon, lat = feature["geometry"]["coordinates"][:2]
        if _km(point, (lat, lon)) > MAX_REVERSE_KM:
            continue
        place = read(feature.get("properties", {}))
        if place and place.get("name"):
            return {**place, "lat": round(lat, 6), "lon": round(lon, 6)}
    return None


def _read_geosearch(props):
    return {"name": _nice(props.get("name") or props.get("label", "").split(",")[0]),
            "label": props.get("borough") or props.get("locality") or "", "kind": props.get("layer") or "address"}


def _read_photon(props):
    street = " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
    name = props.get("name") or street
    area = props.get("district") or props.get("city") or ""
    return {"name": name, "label": ", ".join(p for p in (street if street != name else "", area) if p),
            "kind": props.get("osm_value") or "place"}


def reverse(point):
    """The address at a point: NYC GeoSearch first, then Photon. None when neither knows."""
    key = ("reverse", round(point[0], REVERSE_DECIMALS), round(point[1], REVERSE_DECIMALS))

    def lookup():
        errors = 0
        for fetch, read in ((fetch_geosearch_reverse, _read_geosearch), (fetch_photon_reverse, _read_photon)):
            try:
                place = _first(fetch(point), point, read)
            except (OSError, ValueError, KeyError):
                errors += 1
                continue
            if place:
                return place
        if errors == 2:
            raise OSError("reverse geocoding unavailable")
        return None

    return _remember(key, REVERSE_CACHE_SECONDS, lookup)


@require_GET
def reverse_api(request):
    point = parse_point(request)
    if not point:
        return JsonResponse({"error": "Give lat and lon inside New York City."}, status=400)
    if _over_limit(request, "reverse"):
        return JsonResponse({"error": "Too many lookups, try again in a minute."}, status=429)
    try:
        place = reverse(point)
    except OSError:
        return JsonResponse({"error": "Address lookup is unavailable right now.", "place": None}, status=503)
    response = JsonResponse({"place": place, "source": "NYC GeoSearch (NYC Planning) · © OpenStreetMap contributors"})
    response["Cache-Control"] = "public, max-age=86400"
    return response


# ---------- nearby places ----------

def overpass_query(kind, point, radius=NEARBY_RADIUS_M):
    around = f"(around:{radius},{point[0]},{point[1]})"
    parts = "".join(f"{f}{around};" for f in KINDS[kind])
    return f"[out:json][timeout:10];({parts});out center {MAX_NEARBY * 3};"


def fetch_overpass(query):
    """Raw Overpass call, at most one starting every OVERPASS_GAP_SECONDS from this server."""
    with _lock:
        wait = _overpass_last[0] + OVERPASS_GAP_SECONDS - time.time()
        if wait > OVERPASS_MAX_WAIT_SECONDS:
            raise OSError("nearby search is busy")
        _overpass_last[0] = time.time() + max(0.0, wait)
    if wait > 0:
        time.sleep(wait)
    return _get(OVERPASS_URL, urllib.parse.urlencode({"data": query}).encode())


def simplify_overpass(payload, kind, point):
    """Overpass elements -> [{name, label, lat, lon, kind, distance_m}], nearest first."""
    found, seen = [], set()
    for element in payload.get("elements", []):
        lat = element.get("lat", element.get("center", {}).get("lat"))
        lon = element.get("lon", element.get("center", {}).get("lon"))
        if lat is None or lon is None:
            continue
        tags = element.get("tags", {})
        street = " ".join(p for p in (tags.get("addr:housenumber"), tags.get("addr:street")) if p)
        name = tags.get("name") or (tags.get("brand") if kind != "subway" else None)
        if kind == "subway":
            name = name or tags.get("ref") or "Subway entrance"
        if not name:
            continue
        key = (name.lower(), round(lat, 4), round(lon, 4))
        if key in seen:
            continue
        seen.add(key)
        found.append({"name": name, "label": street, "lat": round(lat, 6), "lon": round(lon, 6), "kind": kind,
                      "distance_m": round(_km(point, (lat, lon)) * 1000),
                      **({"wheelchair": tags["wheelchair"]} if "wheelchair" in tags else {}),
                      **({"hours": tags["opening_hours"]} if "opening_hours" in tags else {})})
    found.sort(key=lambda p: p["distance_m"])
    return found[:MAX_NEARBY]


def nearby(kind, point):
    snapped = (round(point[0], NEARBY_DECIMALS), round(point[1], NEARBY_DECIMALS))
    places = _remember(("nearby", kind, snapped), NEARBY_CACHE_SECONDS,
                       lambda: simplify_overpass(fetch_overpass(overpass_query(kind, snapped)), kind, snapped))
    # distances from the real point, not the rounded one shared with neighbours
    return sorted(({**p, "distance_m": round(_km(point, (p["lat"], p["lon"])) * 1000)} for p in places),
                  key=lambda p: p["distance_m"])


@require_GET
def nearby_api(request):
    point = parse_point(request)
    kind = request.GET.get("kind", "")
    if not point or kind not in KINDS:
        return JsonResponse({"error": f"Give lat, lon and kind (one of {', '.join(KINDS)})."}, status=400)
    if _over_limit(request, "nearby"):
        return JsonResponse({"error": "Too many searches, try again in a minute.", "places": []}, status=429)
    try:
        places = nearby(kind, point)
    except (OSError, ValueError, KeyError):
        return JsonResponse({"error": "Nearby search is unavailable right now.", "places": []}, status=503)
    response = JsonResponse({"places": places, "kind": kind, "radius_m": NEARBY_RADIUS_M,
                             "source": "© OpenStreetMap contributors (Overpass API)"})
    response["Cache-Control"] = "public, max-age=600"
    return response


@require_GET
def entrances_api(request):
    """GET /api/entrances/?bbox=w,s,e,n -> subway entrances and exits in view (MTA data)."""
    from .transit import load_exits, station_name

    try:
        w, s, e, n = (float(x) for x in request.GET.get("bbox", "").split(","))
    except ValueError:
        return JsonResponse({"error": "Give bbox=west,south,east,north."}, status=400)
    if e - w > 0.06 or n - s > 0.06:
        return JsonResponse({"error": "Zoom in.", "entrances": []}, status=400)
    out = []
    for sid, exits in load_exits()["exits"].items():
        for x in exits:
            if w <= x["lon"] <= e and s <= x["lat"] <= n:
                out.append({"station": sid, "name": station_name(sid), "lat": x["lat"], "lon": x["lon"], "kind": x["kind"],
                            "corner": x.get("corner"), "streets": x.get("streets"), "entry": x.get("entry", True)})
    response = JsonResponse({"entrances": out[:500]})
    response["Cache-Control"] = "public, max-age=86400"
    return response
