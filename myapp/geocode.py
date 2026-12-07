"""Address and landmark search ("NYU Tandon", "350 5th Ave") for the trip planner.

Uses Photon (https://photon.komoot.io), a free geocoder built on OpenStreetMap data, so no
API key is needed. To be a good citizen of a free service we:
- only search inside the New York City area (a bounding box),
- cache answers for a day (most people search the same few places),
- limit each visitor to a few searches a minute, and
- never send anything about the user, only the text they typed.
"""
import json
import time
import urllib.parse
import urllib.request
from collections import OrderedDict

from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET

PHOTON_URL = "https://photon.komoot.io/api/"
NYC_BBOX = (-74.27, 40.48, -73.68, 40.93)  # west, south, east, north: the five boroughs
NYC_CENTER = (40.7128, -74.0060)
TIMEOUT_SECONDS = 6
MAX_RESULTS = 6
MIN_QUERY_CHARS = 3
MAX_QUERY_CHARS = 120
CACHE_SIZE = 500
CACHE_SECONDS = 24 * 3600
RATE_LIMIT = 30  # searches per visitor...
RATE_WINDOW_SECONDS = 60  # ...per minute
USER_AGENT = "NYC-Transit-Hub (student project; https://github.com/adityaya2507/NYC-Transit)"

_answers = OrderedDict()  # query -> (saved at, results); a small LRU kept in memory


def fetch(query, near=None):
    """Raw Photon search (network call)."""
    params = {"q": query, "limit": MAX_RESULTS, "bbox": ",".join(str(v) for v in NYC_BBOX), "lang": "en"}
    lat, lon = near or NYC_CENTER
    params.update({"lat": lat, "lon": lon})
    url = f"{PHOTON_URL}?{urllib.parse.urlencode(params)}"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def _label(props):
    """'350 5th Avenue, Manhattan' style second line."""
    street = " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
    area = props.get("district") or props.get("city") or props.get("county")
    return ", ".join(p for p in (street, area) if p)


def simplify(payload):
    """Photon GeoJSON -> [{name, label, lat, lon, kind}], dropping anything outside NYC."""
    west, south, east, north = NYC_BBOX
    places = []
    for feature in payload.get("features", []):
        lon, lat = feature["geometry"]["coordinates"][:2]
        if not (west <= lon <= east and south <= lat <= north):
            continue
        props = feature.get("properties", {})
        name = props.get("name") or " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
        if not name:
            continue
        label = _label(props)
        places.append({
            "name": name,
            "label": label if label != name else (props.get("city") or ""),
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "kind": props.get("osm_value") or props.get("type") or "place",
        })
    # The same place can come back twice (a building and its address).
    seen, unique = set(), []
    for place in places:
        key = (place["name"].lower(), round(place["lat"], 3), round(place["lon"], 3))
        if key not in seen:
            seen.add(key)
            unique.append(place)
    return unique


def search(query):
    key = " ".join(query.lower().split())
    hit = _answers.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        _answers.move_to_end(key)
        return hit[1]
    results = simplify(fetch(query))
    _answers[key] = (time.time(), results)
    while len(_answers) > CACHE_SIZE:
        _answers.popitem(last=False)
    return results


def _over_limit(request):
    """Simple fixed-window limit per visitor (IP), kept in Django's cache."""
    ip = (request.META.get("HTTP_X_FORWARDED_FOR") or request.META.get("REMOTE_ADDR") or "?").split(",")[0].strip()
    bucket = f"geocode:{ip}:{int(time.time() // RATE_WINDOW_SECONDS)}"
    count = cache.get(bucket, 0) + 1
    cache.set(bucket, count, RATE_WINDOW_SECONDS)
    return count > RATE_LIMIT


@require_GET
def geocode_api(request):
    """GET /api/geocode/?q=NYU Tandon -> places in NYC matching the text."""
    query = " ".join(request.GET.get("q", "").split())[:MAX_QUERY_CHARS]
    if len(query) < MIN_QUERY_CHARS:
        return JsonResponse({"results": []})
    if _over_limit(request):
        return JsonResponse({"error": "Too many searches, try again in a minute.", "results": []}, status=429)
    try:
        results = search(query)
    except (OSError, ValueError, KeyError):
        return JsonResponse({"error": "Address search is unavailable right now.", "results": []}, status=503)
    response = JsonResponse({"results": results, "source": "OpenStreetMap via Photon"})
    response["Cache-Control"] = "public, max-age=3600"
    return response
