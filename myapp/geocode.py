"""Address and landmark search ("NYU Tandon", "350 5th Ave") for the trip planner.

Free geocoders, no API key needed:
- NYC GeoSearch (https://geosearch.planninglabs.nyc, NYC Planning's address and landmark
  index, built on the city's own PAD data) and Photon (https://photon.komoot.io, OpenStreetMap)
  for suggestions while you type: both are built for autocomplete. They run in parallel and
  the answers are merged (addresses from GeoSearch, places from both), so one being down
  doesn't stop search;
- Nominatim (https://nominatim.openstreetmap.org) when you press Enter ("full" search). It
  knows far more names (NYU Tandon, Barclays Center), but its usage policy forbids
  search-as-you-type and allows at most one request a second, so we only call it on Enter
  and space our calls out.
To be a good citizen of free services we:
- only search inside the New York City area (a bounding box),
- cache answers for a day (most people search the same few places),
- limit each visitor to a few searches a minute, and
- never send anything about the user, only the text they typed.
"""
import json
import threading
import time
import urllib.parse
import urllib.request
from collections import OrderedDict

from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from . import spelling

PHOTON_URL = "https://photon.komoot.io/api/"
GEOSEARCH_URL = "https://geosearch.planninglabs.nyc/v2/autocomplete"
SAME_PLACE_KM = 0.08  # two answers this close with similar names are the same place
NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_GAP_SECONDS = 1.1  # Nominatim allows one request per second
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

_answers = OrderedDict()  # (engine, query) -> (saved at, results); a small LRU kept in memory
_nominatim_lock = threading.Lock()
_nominatim_last = [0.0]


def _get(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def fetch(query):
    """Raw Photon search (network call)."""
    params = {"q": query, "limit": MAX_RESULTS, "bbox": ",".join(str(v) for v in NYC_BBOX)}
    return _get(f"{PHOTON_URL}?{urllib.parse.urlencode(params)}")


def fetch_geosearch(query):
    """Raw NYC GeoSearch autocomplete (network call)."""
    return _get(f"{GEOSEARCH_URL}?{urllib.parse.urlencode({'text': query, 'size': 10})}")


def _nice(text):
    """'350 5 AVENUE' -> '350 5 Avenue', "BARCLAY'S CENTER" -> "Barclay's Center"."""
    return " ".join(w[:1].upper() + w[1:].lower() if w[:1].isalpha() else w.lower() for w in (text or "").split())


ABBREVIATIONS = {"ft": "Fort", "pk": "Park", "prk": "Park", "plgd": "Playground", "mt": "Mount"}


def _match_rank(name, query):
    """0 exact, 1 starts with the query, 2 has every word, 3 otherwise (lower is better)."""
    n, q = _key_words(name), _key_words(query)
    if not q:
        return 3
    if n == q:
        return 0
    if n[:len(q)] == q:
        return 1
    return 2 if all(any(w.startswith(x) for w in n) for x in q) else 3


def _key_words(text):
    words = "".join(c if c.isalnum() else " " for c in (text or "").lower()).split()
    return [ABBREVIATIONS.get(w, w).lower() for w in words]


def simplify_geosearch(payload, query=""):
    """GeoSearch GeoJSON -> [{name, label, lat, lon, kind}]: one per spot (it lists aliases, like
    'Central Park Zoo' and 'Central Park' at the same point), keeping the name that best matches
    what was typed, best matches first."""
    west, south, east, north = NYC_BBOX
    best = {}  # spot -> (rank, order, place)
    for order, feature in enumerate(payload.get("features", [])):
        lon, lat = feature["geometry"]["coordinates"][:2]
        if not (west <= lon <= east and south <= lat <= north):
            continue
        props = feature.get("properties", {})
        name = _nice(props.get("name") or props.get("label", "").split(",")[0])
        if not name:
            continue
        name = " ".join(ABBREVIATIONS.get(w.lower(), w) if i == 0 or w.lower() in ("pk", "prk", "plgd") else w
                        for i, w in enumerate(name.split()))
        spot = (round(lat, 4), round(lon, 4))
        rank = (_match_rank(name, query), len(name))
        place = {"name": name, "label": props.get("borough") or props.get("locality") or "",
                 "lat": round(lat, 6), "lon": round(lon, 6), "kind": props.get("layer") or "address"}
        if spot not in best or rank < best[spot][0]:
            best[spot] = (rank, best.get(spot, (None, order))[1], place)
    ordered = sorted(best.values(), key=lambda x: (x[0][0], x[1]))
    return [place for _, _, place in ordered]


def _key(name):
    return "".join(c for c in name.lower() if c.isalnum())


def merge(first, second):
    """first's answers, then second's that aren't the same place again."""
    import math

    def km(a, b):
        dlat = math.radians(b["lat"] - a["lat"])
        dlon = math.radians(b["lon"] - a["lon"]) * math.cos(math.radians(a["lat"]))
        return 6371 * math.hypot(dlat, dlon)

    merged = list(first)
    for place in second:
        k = _key(place["name"])
        if any(km(place, m) < SAME_PLACE_KM and (k in _key(m["name"]) or _key(m["name"]) in k or k[:6] == _key(m["name"])[:6])
               for m in merged):
            continue
        merged.append(place)
    return merged


PHOTON_GRACE_SECONDS = 1.5  # after GeoSearch answers, wait this much longer for Photon
PHOTON_QUICK_TIMEOUT = 4
PHOTON_PAUSE_SECONDS = 60  # after Photon times out or fails, skip it for a minute
_photon_paused_until = [0.0]
_pool = None


def _executor():
    global _pool
    if _pool is None:
        from concurrent.futures import ThreadPoolExecutor
        _pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="geocode")
    return _pool


def quick_search(query):
    """Autocomplete: GeoSearch and Photon at the same time; addresses first when the text
    starts with a number, places first otherwise. Raises OSError only if both fail.

    Photon (the public OpenStreetMap instance) is sometimes slow from servers, so suggestions
    don't wait for it: once GeoSearch has answered, Photon gets PHOTON_GRACE_SECONDS more, and
    after a timeout or error it is skipped for PHOTON_PAUSE_SECONDS."""
    from concurrent.futures import TimeoutError as FutureTimeout
    from concurrent.futures import wait

    pool = _executor()
    nyc = pool.submit(lambda: simplify_geosearch(fetch_geosearch(query), query))
    use_photon = time.time() >= _photon_paused_until[0]
    osm = pool.submit(lambda: simplify(fetch(query))) if use_photon else None
    answers = {"nyc": None, "osm": None}
    try:
        answers["nyc"] = nyc.result(timeout=TIMEOUT_SECONDS + 1)
    except Exception:  # noqa: BLE001 - one provider down is fine
        pass
    if osm is not None:
        grace = PHOTON_GRACE_SECONDS if answers["nyc"] is not None else PHOTON_QUICK_TIMEOUT
        done, _ = wait([osm], timeout=grace)
        try:
            if done:
                answers["osm"] = osm.result(timeout=0)
            else:
                raise FutureTimeout()
        except Exception:  # noqa: BLE001
            _photon_paused_until[0] = time.time() + PHOTON_PAUSE_SECONDS
    if answers["nyc"] is None and answers["osm"] is None:
        raise OSError("address search unavailable")
    nyc_places, osm_places = answers["nyc"] or [], answers["osm"] or []
    first, second = (nyc_places, osm_places) if query[:1].isdigit() else (osm_places, nyc_places)
    return merge(first, second)[:MAX_RESULTS]


def fetch_full(query):
    """Raw Nominatim search (network call), at most one a second across the whole server."""
    west, south, east, north = NYC_BBOX
    params = {"q": query, "format": "jsonv2", "addressdetails": 1, "limit": MAX_RESULTS,
              "countrycodes": "us", "bounded": 1, "viewbox": f"{west},{north},{east},{south}"}
    with _nominatim_lock:
        wait = NOMINATIM_GAP_SECONDS - (time.time() - _nominatim_last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            return _get(f"{NOMINATIM_URL}?{urllib.parse.urlencode(params)}")
        finally:
            _nominatim_last[0] = time.time()


def simplify_full(rows):
    """Nominatim rows -> [{name, label, lat, lon, kind}]."""
    places = []
    for row in rows:
        address = row.get("address", {})
        street = " ".join(p for p in (address.get("house_number"), address.get("road")) if p)
        area = address.get("suburb") or address.get("neighbourhood") or address.get("city_district") or address.get("city")
        name = row.get("name") or street or row.get("display_name", "").split(",")[0]
        label = ", ".join(p for p in (street if street != name else "", area) if p)
        places.append({"name": name, "label": label, "lat": round(float(row["lat"]), 6),
                       "lon": round(float(row["lon"]), 6), "kind": row.get("type") or "place"})
    return _unique(places)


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
    return _unique(places)


def _unique(places):
    """The same place can come back twice (a building and its address)."""
    seen, unique = set(), []
    for place in places:
        key = (place["name"].lower(), round(place["lat"], 3), round(place["lon"], 3))
        if key not in seen:
            seen.add(key)
            unique.append(place)
    return unique


def search(query, full=False):
    key = ("full" if full else "quick", " ".join(query.lower().split()))
    hit = _answers.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        _answers.move_to_end(key)
        return hit[1]
    results = simplify_full(fetch_full(query)) if full else quick_search(query)
    _answers[key] = (time.time(), results)
    while len(_answers) > CACHE_SIZE:
        _answers.popitem(last=False)
    return results


def client_ip(request):
    """The visitor's address. Render's proxy *appends* the address it saw to X-Forwarded-For,
    so the last entry is the trustworthy one; earlier entries are whatever the client sent
    (taking the first let anyone dodge the rate limit by sending a fake header)."""
    forwarded = [part.strip() for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if part.strip()]
    return forwarded[-1] if forwarded else (request.META.get("REMOTE_ADDR") or "?")


def _over_limit(request):
    """Simple fixed-window limit per visitor (IP), kept in Django's cache."""
    ip = client_ip(request)
    bucket = f"geocode:{ip}:{int(time.time() // RATE_WINDOW_SECONDS)}"
    count = cache.get(bucket, 0) + 1
    cache.set(bucket, count, RATE_WINDOW_SECONDS)
    return count > RATE_LIMIT


@require_GET
def geocode_api(request):
    """GET /api/geocode/?q=NYU Tandon[&full=1] -> places in NYC matching the text.

    Without full=1: quick suggestions while typing (NYC GeoSearch + Photon). With full=1: the fuller
    search (Nominatim), for when the rider presses Enter.
    """
    query = " ".join(request.GET.get("q", "").split())[:MAX_QUERY_CHARS]
    if len(query) < MIN_QUERY_CHARS:
        return JsonResponse({"results": []})
    if _over_limit(request):
        return JsonResponse({"error": "Too many searches, try again in a minute.", "results": []}, status=429)
    full = request.GET.get("full") == "1"
    corrected = spelling.correct(query)
    results, failed = [], 0
    # A misspelt word ("Fort Tyron") finds nothing at the address services: search the corrected
    # text too, and put its answers first.
    for text in ([corrected] if corrected else []) + [query]:
        try:
            found = search(text, full=full)
        except (OSError, ValueError, KeyError):
            failed += 1
            continue
        results = merge(results, found) if results else found
    if not results and failed == (2 if corrected else 1):
        return JsonResponse({"error": "Address search is unavailable right now.", "results": []}, status=503)
    source = "© OpenStreetMap contributors" if full else "NYC GeoSearch (NYC Planning) · © OpenStreetMap contributors"
    payload = {"results": results[:MAX_RESULTS], "source": source}
    if corrected and results:
        payload["corrected"] = corrected
    response = JsonResponse(payload)
    response["Cache-Control"] = "public, max-age=3600"
    return response
