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
from .httpfetch import read_capped
import json
import re
import socket
import threading
import time
import urllib.error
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
EMPTY_CACHE_SECONDS = 300  # an empty answer may mean a provider was struggling
RATE_LIMIT = 30  # searches per visitor...
RATE_WINDOW_SECONDS = 60  # ...per minute
USER_AGENT = "NYC-Transit-Hub (student project; https://github.com/adityaya2507/NYC-Transit)"
# A provider can fail by being unreachable (OSError, incl. HTTPError), by sending
# unparseable JSON (ValueError), or by sending JSON of an unexpected shape, which
# the simplify_* readers surface as KeyError/TypeError/AttributeError/IndexError.
# All of these are that provider's failure, never a 500 for the rider, and never a
# reason to discard a healthy provider's answers.
PROVIDER_ERRORS = (OSError, ValueError, KeyError, TypeError, AttributeError, IndexError)

_answers = OrderedDict()  # (engine, query, near) -> (saved at, results, provider states); a small LRU kept in memory
_DEGRADED_STATES = ("timeout", "error", "paused")


def _merge_report(report, states):
    """Fold provider states into `report`; a degraded state is never overwritten by a
    healthy one, so a partial answer stays visibly partial however it was reached."""
    if report is None:
        return
    for name, state in states.items():
        if state in _DEGRADED_STATES or report.get(name) not in _DEGRADED_STATES:
            report[name] = state


_nominatim_lock = threading.Lock()
_nominatim_last = [0.0]


def _get(url, timeout=TIMEOUT_SECONDS):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept-Language": "en"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(read_capped(response))


def fetch(query, near=None, timeout=TIMEOUT_SECONDS):
    """Raw Photon search (network call). `near` (lat, lon) ranks closer branches first."""
    params = {"q": query, "limit": PHOTON_LIMIT, "bbox": ",".join(str(v) for v in NYC_BBOX)}
    if near:
        params.update({"lat": near[0], "lon": near[1], "location_bias_scale": 0.3})
    return _get(f"{PHOTON_URL}?{urllib.parse.urlencode(params)}", timeout)


def fetch_geosearch(query, near=None, timeout=TIMEOUT_SECONDS):
    """Raw NYC GeoSearch autocomplete (network call)."""
    params = {"text": query, "size": 10}
    if near:
        params.update({"focus.point.lat": near[0], "focus.point.lon": near[1]})
    return _get(f"{GEOSEARCH_URL}?{urllib.parse.urlencode(params)}", timeout)


# Names the city's data writes in capitals that must stay that way (or have their own casing).
KEEP_CASE = {w.lower(): w for w in (
    "NYU CUNY SUNY JFK LGA EWR MTA NYC NYPD FDNY NYCHA LIRR PATH YMCA YWCA BMCC CCNY LIU FIT SVA "
    "MLK FDR UN USA US NJ NY PS IS MS JHS HS HHC CVS IKEA TD AMC NBC CBS ABC ESPN UPS USPS DMV II III IV "
    "MoMA MoMA PS1 SoHo NoHo NoMad TriBeCa DUMBO BAM LaGuardia McCarren"
).split()}
KEEP_CASE.update({"momaps1": "MoMA PS1", "tribeca": "Tribeca"})


def _nice_word(word):
    if not word[:1].isalpha():
        return word.lower()  # "34TH" -> "34th", "69-10" stays
    if word.lower() in KEEP_CASE:
        return KEEP_CASE[word.lower()]
    if "-" in word:
        return "-".join(_nice_word(part) for part in word.split("-"))
    low = word.lower()
    if low.startswith("mc") and len(low) > 3:
        return "Mc" + low[2:3].upper() + low[3:]  # MCDONALD'S -> McDonald's
    if len(low) > 2 and low[1] == "'" and low[0] in "od":
        return low[0].upper() + "'" + low[2:3].upper() + low[3:]  # O'NEILL -> O'Neill
    return low[:1].upper() + low[1:]


def _nice(text):
    """City data comes in capitals: '350 5 AVENUE' -> '350 5 Avenue', 'NYU LANGONE' -> 'NYU Langone',
    "MCDONALD'S" -> "McDonald's". Text that already has mixed case is left exactly as written."""
    text = " ".join((text or "").split())
    if text != text.upper():
        return text
    words = [_nice_word(w) for w in text.split()]
    for i, word in enumerate(words[:-1]):
        # '34 AVENUE' -> '34th Avenue' (not the house number in '350 5 AVENUE', and never '69-10').
        if word.isdigit() and words[i + 1].lower() in STREET_TYPES and (i > 0 or len(words) == 2):
            words[i] = _ordinal(int(word))
    return " ".join(words)


STREET_TYPES = {"street", "avenue", "road", "place", "drive", "terrace", "lane", "court", "boulevard"}


def _ordinal(n):
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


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


# Matching-only expansions: catalog names abbreviate ("Jackson Hts-Roosevelt Av",
# "Astoria-Ditmars Blvd") while riders type the long form, and vice versa.
KEY_ABBREVIATIONS = {"hts": "heights", "av": "avenue", "ave": "avenue", "blvd": "boulevard",
                     "st": "street", "str": "street", "rd": "road", "sq": "square", "pl": "place",
                     "dr": "drive", "ln": "lane", "ct": "court", "ter": "terrace", "pkwy": "parkway",
                     "hwy": "highway", "jct": "junction", "ft": "fort", "mt": "mount", "pk": "park"}


def _key_words(text):
    text = (text or "").lower().replace("'", "").replace("\u2019", "")  # "junior's" = "juniors"
    words = "".join(c if c.isalnum() else " " for c in text).split()
    return [KEY_ABBREVIATIONS.get(w, w) for w in words]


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
        street = " ".join(p for p in (props.get("housenumber"), _nice(props.get("street") or "")) if p)
        area = _nice(props.get("neighbourhood") or "")
        borough = props.get("borough") or props.get("locality") or ""
        layer = props.get("layer") or "address"
        place = {"name": name, "label": ", ".join(p for p in (area, borough) if p),
                 "address": ", ".join(p for p in (street if street.lower() != name.lower() else "", area, borough, props.get("postalcode")) if p),
                 "area": area or borough, "category": "address" if layer in ("address", "pad", "street") else "place",
                 "lat": round(lat, 6), "lon": round(lon, 6), "kind": layer}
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
PHOTON_LIMIT = 10  # enough for several branches of a chain
GEOSEARCH_TIMEOUT = 4
RETRY_PAUSE_SECONDS = 0.3
BREAKER_FAILURES = 2  # this many failures in a row...
BREAKER_SECONDS = 60  # ...and a provider is skipped for a minute (no hammering a struggling service)
_breakers = {"geosearch": [0, 0.0], "photon": [0, 0.0], "nominatim": [0, 0.0]}  # name -> [failures, paused until]
_pool = None


def _executor():
    global _pool
    if _pool is None:
        from concurrent.futures import ThreadPoolExecutor
        _pool = ThreadPoolExecutor(max_workers=8, thread_name_prefix="geocode")
    return _pool


def _available(name):
    return time.time() >= _breakers[name][1]


def reset_providers():
    """Forget failures and cached answers (tests; after an outage is fixed)."""
    _answers.clear()
    for state in _breakers.values():
        state[0], state[1] = 0, 0.0


def _record(name, ok, now=False):
    state = _breakers[name]
    if ok:
        state[0] = 0
        return
    state[0] += 1
    if now or state[0] >= BREAKER_FAILURES:
        state[1] = time.time() + BREAKER_SECONDS
        state[0] = 0


def _attempt(name, call, retries=1):
    """Run a provider call; one quick retry after a dropped connection or a server error (not
    after a timeout: that would only double the wait, and not after a 429 or a malformed
    payload: asking again straight away only hammers a provider that just said "slow down"
    or sent something we cannot read). A 429 pauses the provider at once via the breaker.
    Returns ('ok' | 'timeout' | 'error', result)."""
    outcome = "error"
    pause_now = False
    for attempt in range(retries + 1):
        try:
            result = call()
            _record(name, True)
            return "ok", result
        except (socket.timeout, TimeoutError):
            outcome = "timeout"
            break
        except urllib.error.HTTPError as exc:
            outcome = "error"
            if exc.code == 429:
                pause_now = True
                break
        except (TypeError, AttributeError, IndexError):
            outcome = "error"  # well-formed JSON of an unexpected shape: retrying won't fix it
            break
        except (OSError, ValueError, KeyError) as exc:
            slow = isinstance(getattr(exc, "reason", None), (socket.timeout, TimeoutError))
            outcome = "timeout" if slow else "error"
            if outcome == "timeout":
                break
        if attempt == retries:
            break
        time.sleep(RETRY_PAUSE_SECONDS)
    _record(name, False, now=pause_now)
    return outcome, None


def _distance_km(a, near):
    import math
    dlat = math.radians(a["lat"] - near[0])
    dlon = math.radians(a["lon"] - near[1]) * math.cos(math.radians(near[0]))
    return 6371 * math.hypot(dlat, dlon)


def quick_search(query, near=None, report=None):
    """Autocomplete: GeoSearch and Photon at the same time; addresses first when the text starts
    with a number, places first otherwise; then closest first among equally good matches.
    If both are down, Nominatim (one request a second, server-wide) is the fallback.
    `report` gets each provider's outcome: ok / timeout / error / paused. Raises OSError only if
    every provider failed (so "no such place" and "search is down" are never confused)."""
    from concurrent.futures import wait

    report = report if report is not None else {}
    pool = _executor()
    jobs = {}
    if _available("geosearch"):
        jobs["geosearch"] = pool.submit(_attempt, "geosearch", lambda: simplify_geosearch(fetch_geosearch(query, near, GEOSEARCH_TIMEOUT), query))
    else:
        report["geosearch"] = "paused"
    if _available("photon"):
        jobs["photon"] = pool.submit(_attempt, "photon", lambda: simplify(fetch(query, near, PHOTON_QUICK_TIMEOUT)), 0)
    else:
        report["photon"] = "paused"
    answers = {}
    if "geosearch" in jobs:
        report["geosearch"], answers["geosearch"] = jobs["geosearch"].result()
    if "photon" in jobs:
        grace = PHOTON_GRACE_SECONDS if answers.get("geosearch") is not None else PHOTON_QUICK_TIMEOUT + 1
        done, _ = wait([jobs["photon"]], timeout=grace)
        if done:
            report["photon"], answers["photon"] = jobs["photon"].result()
        else:
            report["photon"] = "timeout"
            _record("photon", False, now=True)  # slow from servers: don't keep waiting on it
    nyc, osm = answers.get("geosearch"), answers.get("photon")
    if nyc is None and osm is None:
        if _available("nominatim"):
            report["nominatim"], rows = _attempt("nominatim", lambda: simplify_full(fetch_full(query)), 0)
            if rows is not None:
                return rows[:MAX_RESULTS]
        raise OSError("every address search provider failed")
    nyc, osm = nyc or [], osm or []
    first, second = (nyc, osm) if query[:1].isdigit() else (osm, nyc)
    merged = merge(first, second)
    if near:
        # Equally good matches (a chain's branches) closest first; better matches still lead.
        merged.sort(key=lambda p: (_match_rank(p["name"], query) if not query[:1].isdigit() else 0, _distance_km(p, near)))
        for p in merged:
            p["km"] = round(_distance_km(p, near), 2)
    return merged[:MAX_RESULTS + 2]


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
        borough = address.get("borough") or address.get("county") or ""
        places.append({"name": name, "label": label, "lat": round(float(row["lat"]), 6),
                       "address": ", ".join(p for p in (street if street != name else "", area, borough, address.get("postcode")) if p),
                       "area": area or "", "category": category_of(row.get("category"), row.get("type")),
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
        if props.get("state") and props["state"] != "New York":
            continue  # the box around the city takes in parts of New Jersey (Newark's "Penn Station")
        name = props.get("name") or " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
        if not name:
            continue
        label = _label(props)
        street = " ".join(p for p in (props.get("housenumber"), props.get("street")) if p)
        area = props.get("district") or props.get("locality") or ""
        borough = props.get("city") if props.get("city") and props.get("city") != "New York" else props.get("county") or ""
        places.append({
            "name": name,
            "label": label if label != name else (props.get("city") or ""),
            "address": ", ".join(p for p in (street if street != name else "", area, borough, props.get("postcode")) if p),
            "area": area or borough,
            "category": category_of(props.get("osm_key"), props.get("osm_value"), props.get("type")),
            "lat": round(lat, 6),
            "lon": round(lon, 6),
            "kind": props.get("osm_value") or props.get("type") or "place",
        })
    return _unique(places)


# OpenStreetMap tags -> the few categories riders recognise (the browser translates them).
CATEGORY_BY_VALUE = {
    "restaurant": "restaurant", "fast_food": "restaurant", "food_court": "restaurant",
    "cafe": "cafe", "coffee_shop": "cafe", "bar": "bar", "pub": "bar", "biergarten": "bar",
    "university": "university", "college": "university", "school": "school", "kindergarten": "school",
    "hospital": "hospital", "clinic": "hospital", "doctors": "hospital", "pharmacy": "pharmacy",
    "museum": "museum", "gallery": "museum", "arts_centre": "museum", "theatre": "theatre", "cinema": "cinema",
    "park": "park", "garden": "park", "playground": "park", "nature_reserve": "park", "zoo": "attraction",
    "attraction": "attraction", "viewpoint": "attraction", "monument": "attraction", "memorial": "attraction",
    "hotel": "hotel", "hostel": "hotel", "library": "library", "place_of_worship": "worship",
    "stadium": "stadium", "sports_centre": "stadium", "supermarket": "shop", "convenience": "shop",
    "mall": "shop", "department_store": "shop", "clothes": "shop", "bakery": "shop", "bank": "bank",
    "station": "station", "subway_entrance": "station", "bus_station": "station", "ferry_terminal": "station",
    "aerodrome": "airport", "terminal": "airport", "townhall": "government", "courthouse": "government",
    "post_office": "government", "police": "government", "fire_station": "government",
}


def category_of(key, value, kind=None):
    if value in CATEGORY_BY_VALUE:
        return CATEGORY_BY_VALUE[value]
    if key == "shop":
        return "shop"
    if key in ("place", "boundary") or kind in ("city", "district", "locality"):
        return "area"
    if key == "highway" or kind == "street":
        return "street"
    if kind == "house" or (key == "building" and value in ("yes", "residential", "apartments")):
        return "address"
    return "place"


def _unique(places):
    """The same place can come back twice (a building and its address)."""
    seen, unique = set(), []
    for place in places:
        key = (place["name"].lower(), round(place["lat"], 3), round(place["lon"], 3))
        if key not in seen:
            seen.add(key)
            unique.append(place)
    return unique


def search(query, full=False, near=None, report=None):
    """Cached search. `near` is rounded to ~100 m (no exact positions kept; nearby riders share cache entries); an empty
    or degraded answer is cached for only a few minutes (a provider may have been half-down), and the provider states
    are kept with it, so a repeat search never upgrades a partial answer to a healthy one."""
    near = (round(near[0], 3), round(near[1], 3)) if near else None
    key = ("full" if full else "quick", " ".join(query.lower().split()), near)
    hit = _answers.get(key)
    if hit:
        saved_at, results, states = hit
        degraded = any(state in _DEGRADED_STATES for state in states.values())
        if time.time() - saved_at < (CACHE_SECONDS if results and not degraded else EMPTY_CACHE_SECONDS):
            _answers.move_to_end(key)
            _merge_report(report, states)
            if report is not None:
                report["cache"] = "hit"
            return results
    states = {}
    if full:
        if not _available("nominatim"):  # breaker paused (e.g. it just told us 429): don't ask again yet
            _merge_report(report, {"nominatim": "paused"})
            raise OSError("fuller search unavailable")
        status, results = _attempt("nominatim", lambda: simplify_full(fetch_full(query)), 1)
        states["nominatim"] = status
        _merge_report(report, states)
        if results is None:
            raise OSError("fuller search unavailable")
        if near:
            for place in results:
                place["km"] = round(_distance_km(place, near), 2)
    else:
        try:
            results = quick_search(query, near, states)
        finally:  # an all-providers-down raise must still report timeout vs outage
            _merge_report(report, states)
    _answers[key] = (time.time(), results, states)
    while len(_answers) > CACHE_SIZE:
        _answers.popitem(last=False)
    return results


IPV6_BUCKET_PREFIXLEN = 64  # one household/subnet shares a rate-limit bucket


def _parse_ip(value):
    """A parsed, normalised IP address, or None for anything that isn't one."""
    import ipaddress

    try:
        address = ipaddress.ip_address((value or "").strip().split("%", 1)[0])
    except ValueError:
        return None
    mapped = getattr(address, "ipv4_mapped", None)  # ::ffff:1.2.3.4 is 1.2.3.4
    return mapped if mapped is not None else address


def client_ip(request):
    """The visitor's address, as a normalised IP string ("?" if unknown).

    X-Forwarded-For is honoured only when TRUST_PROXY_HEADERS is on (set in
    render.yaml, where Render's proxy *appends* the address it saw, so the last
    entry is the trustworthy one and earlier entries are whatever the client
    sent). With trust off the header is ignored entirely. An unparseable last
    entry falls back to REMOTE_ADDR rather than becoming a cache key."""
    from django.conf import settings

    if getattr(settings, "TRUST_PROXY_HEADERS", False):
        forwarded = [part.strip() for part in request.META.get("HTTP_X_FORWARDED_FOR", "").split(",") if part.strip()]
        if forwarded:
            address = _parse_ip(forwarded[-1])
            if address is not None:
                return str(address)
    address = _parse_ip(request.META.get("REMOTE_ADDR"))
    return str(address) if address is not None else "?"


def client_ip_bucket(request):
    """The rate-limit bucket for a visitor: the exact IPv4 address, or the /64
    network for IPv6 (addresses within a /64 are one household and are cheap to
    rotate, so per-address buckets would reset the limit). Use this for limit
    keys only; exact-address checks (the admin allowlist) use client_ip."""
    import ipaddress

    address = _parse_ip(client_ip(request))
    if address is None:
        return "?"
    if address.version == 6:
        return str(ipaddress.ip_network(f"{address}/{IPV6_BUCKET_PREFIXLEN}", strict=False))
    return str(address)


def _over_limit(request):
    """Simple fixed-window limit per visitor (IP), kept in Django's cache."""
    bucket = f"geocode:{client_ip_bucket(request)}:{int(time.time() // RATE_WINDOW_SECONDS)}"
    count = cache.get(bucket, 0) + 1
    cache.set(bucket, count, RATE_WINDOW_SECONDS)
    return count > RATE_LIMIT


# What New Yorkers type -> the place's full name (searched first, shown as "results for ...").
ALIASES = {
    "jfk": "John F. Kennedy International Airport", "jfk airport": "John F. Kennedy International Airport",
    "lga": "LaGuardia Airport", "laguardia": "LaGuardia Airport",
    "msg": "Madison Square Garden", "the met": "Metropolitan Museum of Art", "moma": "Museum of Modern Art",
    "amnh": "American Museum of Natural History", "wtc": "World Trade Center", "unsq": "Union Square",
    "penn station": "Pennsylvania Station", "port authority": "Port Authority Bus Terminal",
}


# ---------- understanding what was typed ----------

CONNECTORS = (" near ", " at ", " in ", " by ", " on ", " @ ", ", ")
POSTAL = re.compile(r"^(1[01]\d{3})$")  # NYC ZIP codes are 100xx-104xx and 110xx-116xx
NEAR_PLACE_KM = 1.5  # a business "at" a place must be this close to it


def good_match(results, query):
    """True when some answer contains every word typed (or is the address typed)."""
    return any(_match_rank(p["name"], query) <= 2 for p in results[:MAX_RESULTS])


# Queens addresses are hyphenated ("37-10 Ditmars Blvd": cross street, then house).
# Riders type the hyphen as a space, a dash variant, or not at all; the address
# services only know the hyphenated form, so search that form alongside the typed
# text (the typed text still wins when it matches at least as well).
_QUEENS_SPACED = re.compile(r"^(\d{1,3})\s*[-\u2010-\u2015/]\s*(\d{2})\s+(\S.*)$")
_QUEENS_SPACE = re.compile(r"^(\d{1,3})\s(\d{2})\s+([A-Za-z]\S.*)$")
_QUEENS_JOINED = re.compile(r"^(\d{2})(\d{2})\s+([A-Za-z]\S.*)$")


def queens_hyphen_variant(query):
    """'37 10 Ditmars Blvd' / '37\u201310 Ditmars Blvd' / '3710 Ditmars Blvd' -> '37-10 Ditmars Blvd'.

    None when the text is already hyphenated or does not look like a Queens address.
    A following street-type word alone ('12 34 Street') is not treated as Queens, and
    the joined form is only an alternate search: a real four-digit house number
    ('3710 Broadway') still wins through the typed-first check in geocode_api.
    """
    text = " ".join((query or "").split())
    match = _QUEENS_SPACED.match(text)
    if match and "-" not in text.split()[0]:
        return f"{match.group(1)}-{match.group(2)} {match.group(3)}"
    for pattern in (_QUEENS_SPACE, _QUEENS_JOINED):
        match = pattern.match(text)
        if match and match.group(3).split()[0].lower().strip(".,") not in STREET_TYPES:
            return f"{match.group(1)}-{match.group(2)} {match.group(3)}"
    return None


# ---------- local station search (no provider needed) ----------

# The bundled catalog is the subway. A query naming another mode must not be
# answered with a subway station of a similar name ("Fordham Metro-North" is not
# Fordham Rd, "Murray Hill LIRR" has no subway namesake): those need their own
# catalogs, so return nothing local rather than a wrong station.
_OTHER_MODE = (("lirr",), ("metro", "north"), ("metronorth",), ("sir",),
               ("staten", "island", "railway"), ("path",), ("airtrain",),
               ("amtrak",), ("ferry",), ("nj", "transit"))
_STATION_FILLER = {"station", "subway", "stop", "train", "mta", "nyc"}


def _station_rows():
    try:
        from .stations import catalog
        return [row for row in catalog().get("stations", []) if row.get("lat") is not None]
    except Exception:  # noqa: BLE001 - local search is a fallback, never fatal
        return []


def _contains_phrase(words, phrase):
    return any(words[i:i + len(phrase)] == list(phrase) for i in range(len(words) - len(phrase) + 1))


def local_station_search(query, near=None, limit=3):
    """Subway stations from the bundled catalog matching the typed text.

    Strong matches only: the cleaned query (filler like 'station' removed) is the
    station name, a prefix of it, or every typed word prefix-matches a station
    word (partial typing, 'Broadway Junc'), or the station name is contained in
    the query ('Broadway Junction Brooklyn'). A single word is enough only
    when it is at least five letters and prefix-matches a station word
    ('Astoria' offers Astoria-Ditmars Blvd, as a station suggestion when
    providers are down or empty -- never as the neighbourhood itself); a
    short/common word ('23') is not enough on its own unless it is the
    whole name. Returns place dicts in the provider shape, best first.
    """
    words = _key_words(query)
    if any(_contains_phrase(words, phrase) for phrase in _OTHER_MODE):
        return []
    cleaned = [w for w in words if w not in _STATION_FILLER]
    if not cleaned:
        return []
    # "620 Atlantic Avenue" is a house, not Atlantic Av: a number typed first must be part of the station's name,
    # unless the rider says it's a station ("7 train station").
    house = words[0] if words[0][0].isdigit() and not _station_intent(query) else None
    scored = []
    for row in _station_rows():
        name_words = _key_words(row.get("name"))
        if not name_words:
            continue
        if house and house not in name_words:
            continue
        if cleaned == name_words:
            score = 0
        elif name_words[:len(cleaned)] == cleaned and (len(cleaned) >= 2 or len(cleaned[0]) >= 5):
            score = 1
        elif all(any(nw.startswith(w) for nw in name_words) for w in cleaned) and \
                (len(cleaned) >= 2 or len(cleaned[0]) >= 5):
            score = 2
        elif len(name_words) >= 2 and _contains_phrase(cleaned, name_words):
            score = 3  # only part of what was typed: "Union Sq 14 St" is 14 St-Union Sq before 14 St
        else:
            continue
        place = {"name": f"{row['name']} station",
                 "label": "Subway" + (f" \u00b7 {' '.join(row.get('lines', [])[:6])}" if row.get("lines") else ""),
                 "address": "", "area": "", "category": "station", "kind": "station",
                 "lat": round(float(row["lat"]), 6), "lon": round(float(row["lon"]), 6),
                 "station_id": row.get("id")}
        distance = _distance_km(place, near) if near else 0.0
        if near:
            place["km"] = round(distance, 2)
        scored.append((score, distance, row["name"], place))
    scored.sort(key=lambda item: item[:3])
    return [place for _, _, _, place in scored[:limit]]


def _station_intent(query):
    return bool(set(_key_words(query)) & {"station", "subway", "stop"})


# Words that describe a kind of place rather than a business name. When only
# these are missing from an area/park answer ('Central Park Zoo' -> Central
# Park) the area is a reasonable destination; when a business name is missing
# ('Trader Joe's Cobble Hill' -> Cobble Hill Park) it is the wrong place.
GENERIC_PLACE_WORDS = {
    "park", "zoo", "museum", "library", "school", "hospital", "station", "center",
    "centre", "market", "mall", "plaza", "square", "garden", "gardens", "field",
    "playground", "terminal", "airport", "university", "college", "campus",
    "theater", "theatre", "stadium", "arena", "cemetery", "beach", "pier",
    "wholesale", "club", "store", "shop", "restaurant", "cafe", "coffee",
    "pharmacy", "bank", "hotel", "church", "synagogue", "mosque", "temple",
}
_AREA_KINDS = {"neighbourhood", "neighborhood", "locality", "district", "borough",
               "city", "county", "park", "suburb"}


def _is_area_suffix_match(place, query):
    """True when an area/park answer matches only the area part of a longer
    'business + area' query, i.e. presenting it as the answer sends the rider
    to the neighbourhood instead of the business they named."""
    if place.get("category") not in ("area", "park") and place.get("kind") not in _AREA_KINDS:
        return False
    query_words = _key_words(query)
    name_words = [w for w in _key_words(place.get("name")) if w not in GENERIC_PLACE_WORDS]
    if len(query_words) < 3 or not name_words:
        return False
    if not all(w in query_words for w in name_words):
        return False
    missing = [w for w in query_words if w not in _key_words(place.get("name"))
               and w not in GENERIC_PLACE_WORDS and len(w) >= 2]
    return bool(missing)


def _drop_area_suffix_matches(results, query):
    return [place for place in results if not _is_area_suffix_match(place, query)]


def split_name_and_place(query):
    """'Shake Shack Madison Square Park' -> ('Shake Shack', 'Madison Square Park'),
    'MTA headquarters 2 Broadway' -> ('MTA headquarters', '2 Broadway'),
    'pizza near Union Square' -> ('pizza', 'Union Square'). Candidates, most likely first; the
    caller checks each place against the address services, so nothing is hard-coded."""
    low = f" {query.lower()} "
    for word in CONNECTORS:
        i = low.find(word)
        if 0 < i:
            name, place = query[: i - 1].strip(" ,"), query[i - 1 + len(word):].strip(" ,")
            if name and place:
                return [(name, place)]
    words = query.split()
    if len(words) == 2:
        return [(words[0], words[1])]  # "Starbucks Astoria"
    if len(words) < 2:
        return []
    found = []
    # A house number starts the place: "... 2 Broadway", "... 350 5th Ave".
    for k in range(1, len(words) - 1):
        if words[k][:1].isdigit() and not words[0][:1].isdigit():
            found.append((" ".join(words[:k]), " ".join(words[k:])))
            break
    # Otherwise the last two to four words may name the place.
    for size in (3, 2, 4):
        if len(words) - size >= 1:
            found.append((" ".join(words[:-size]), " ".join(words[-size:])))
    seen, unique = set(), []
    for pair in found:
        if pair not in seen:
            seen.add(pair)
            unique.append(pair)
    return unique[:4]


def search_name_near_place(query, near=None, report=None):
    """For 'business + place' text that found nothing as a whole: find the place, then the
    business close to it. If only the place is found, offer the place (an address the rider
    typed is a fine destination). Returns [] when no reading of the text works.

    A place-only answer is only offered when the place part is an address
    ('MTA headquarters 2 Broadway'): for 'Trader Joe's Cobble Hill' the park or
    neighbourhood alone is the wrong destination, so other readings are tried
    and, failing a business match, nothing is promoted. The business is also
    searched without the near bias (a degraded provider may only answer the
    plain name) and accepted within a wider radius when the place part is a
    whole neighbourhood/borough rather than a point.
    """
    place_fallback = None
    places_tried = 0
    for name, place_text in split_name_and_place(query):
        try:
            places = search(place_text, near=near, report=report)
        except PROVIDER_ERRORS:
            continue
        place = next((p for p in places if _match_rank(p["name"], place_text) <= 1), None)
        if not place:
            continue
        places_tried += 1
        spot = (place["lat"], place["lon"])
        radius = NEAR_PLACE_KM
        if place.get("category") == "area" or place.get("kind") in _AREA_KINDS:
            radius = 8.0  # 'Trader Joe's Staten Island': the place point is a borough centre
        elif place.get("category") == "park":
            radius = 5.0  # a park named for the neighbourhood ('College Point Field') is not its centre
        found, seen = [], set()
        for bias in (spot, None):
            try:
                rows = search(name, near=bias, report=report)
            except PROVIDER_ERRORS:
                rows = []
            for row in rows:
                key = (_key(row["name"]), round(row["lat"], 4), round(row["lon"], 4))
                if key not in seen:
                    seen.add(key)
                    found.append(row)
            if any(_distance_km(row, spot) <= radius and _match_rank(row["name"], name) <= 2
                   and not _is_area_suffix_match(row, query) for row in found):
                break  # the biased search already found it; no second provider call
        close = [dict(p) for p in found if _distance_km(p, spot) <= radius
                 and _match_rank(p["name"], name) <= 2 and not _is_area_suffix_match(p, query)]
        close.sort(key=lambda p: _distance_km(p, spot))
        for p in close:
            p["near"] = place["name"]
        split = {"name": name, "place": place["name"], "lat": place["lat"], "lon": place["lon"]}
        if close:
            return close + [dict(place, matched="place", split=split)]
        if place_fallback is None and place_text[:1].isdigit():
            place_fallback = [dict(place, matched="place", split=split)]
        if places_tried >= 2:
            break  # bound extra provider calls when providers are degraded
    return place_fallback or []

def fetch_postal(code):
    """A ZIP code's centre (Nominatim's structured search; one request a second, server-wide)."""
    params = {"postalcode": code, "countrycodes": "us", "format": "jsonv2", "addressdetails": 1, "limit": 1}
    with _nominatim_lock:
        wait = NOMINATIM_GAP_SECONDS - (time.time() - _nominatim_last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            return _get(f"{NOMINATIM_URL}?{urllib.parse.urlencode(params)}")
        finally:
            _nominatim_last[0] = time.time()


def search_postal(code):
    key = ("postal", code, None)
    hit = _answers.get(key)
    if hit and time.time() - hit[0] < CACHE_SECONDS:
        return hit[1]
    west, south, east, north = NYC_BBOX
    places = []
    for row in fetch_postal(code) or []:
        lat, lon = float(row["lat"]), float(row["lon"])
        if not (south <= lat <= north and west <= lon <= east):
            continue
        address = row.get("address", {})
        area = address.get("suburb") or address.get("neighbourhood") or address.get("city_district") or address.get("city") or ""
        places.append({"name": f"ZIP {code}", "label": area, "address": ", ".join(p for p in (area, address.get("borough") or address.get("county"), code) if p),
                       "area": area, "category": "area", "lat": round(lat, 6), "lon": round(lon, 6), "kind": "postcode"})
    _answers[key] = (time.time(), places, {})
    return places


def add_transit_access(results):
    """The nearest subway station to each answer, and roughly how far ('Jackson Hts-Roosevelt Av, 300 m')."""
    try:
        from .stations import catalog
        stations = [s for s in catalog()["stations"] if s.get("lat") is not None]
    except Exception:  # noqa: BLE001 - the answer is still useful without it
        return results
    for place in results:
        best = min(stations, key=lambda s: (s["lat"] - place["lat"]) ** 2 + ((s["lon"] - place["lon"]) * 0.76) ** 2, default=None)
        if not best:
            continue
        metres = round(_distance_km(place, (best["lat"], best["lon"])) * 1000)
        if metres <= 1500:
            place["station"] = {"id": best["id"], "name": best["name"], "lines": best.get("lines", [])[:6], "m": metres}
    return results


def _near(request):
    """Optional ?near=lat,lon (the rider's area) inside NYC, for ranking a chain's branches."""
    try:
        lat, lon = (float(v) for v in request.GET.get("near", "").split(",")[:2])
    except ValueError:
        return None
    west, south, east, north = NYC_BBOX
    return (lat, lon) if south <= lat <= north and west <= lon <= east else None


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
    near = _near(request)
    alias = ALIASES.get(" ".join(_key_words(query)))
    corrected = alias or spelling.correct(query)
    results, failed, report = [], 0, {}
    # A misspelt word ("Fort Tyron") finds nothing at the address services: search the corrected
    # text too, and put its answers first.
    if not full and POSTAL.match(query):
        # "11372" is a ZIP code, not house number 11372 on some street.
        try:
            zip_places = search_postal(query)
        except PROVIDER_ERRORS:
            zip_places = []
        if zip_places:
            payload = {"results": add_transit_access(zip_places), "source": "© OpenStreetMap contributors", "status": "ok"}
            return JsonResponse(payload)
    found_for = {}
    for text in ([corrected] if corrected else []) + [query]:
        try:
            found_for[text] = search(text, full=full, near=near, report=report)
        except PROVIDER_ERRORS:
            failed += 1
            continue
        results = merge(results, found_for[text]) if results else found_for[text]
    hyphenated = None if corrected or failed or good_match(results, query) else queens_hyphen_variant(query)
    if hyphenated:
        # Only when what was typed found nothing good, in quick and full search alike:
        # most four-digit house numbers are not in Queens ("1501 Broadway"), and a second
        # lookup for each of them would double the load on the free services.
        try:
            found_for[hyphenated] = search(hyphenated, full=full, near=near, report=report)
        except PROVIDER_ERRORS:
            found_for[hyphenated] = []
        if found_for[hyphenated]:
            corrected = hyphenated
            results = merge(found_for[hyphenated], results)
    typed = found_for.get(query) or []
    best = lambda places, text: min((_match_rank(p["name"], text) for p in places), default=9)  # noqa: E731
    if corrected and not alias and typed and best(typed, query) <= best(found_for.get(corrected) or [], corrected):
        # What was typed matches a real place at least as well as the "correction" does
        # ("450 Clarkson Avenue" is not a typo for Classon, "Juniors" not for "Junius"): its
        # answers come first, best matches first, and nothing was "corrected".
        typed = sorted(typed, key=lambda p: _match_rank(p["name"], query))
        results = merge(typed, found_for.get(corrected) or [])
        corrected = None
    # Local subway stations need no provider: they lead when the rider asked for
    # a station (or typed a station name exactly), and otherwise fill in when
    # providers are empty/degraded or matched nothing well. This also answers
    # station searches during a provider outage instead of a 503.
    local = local_station_search(query, near)
    if not local and corrected and not alias:
        local = local_station_search(corrected, near)
    cleaned = [w for w in _key_words(query) if w not in _STATION_FILLER]
    exact_local = bool(local) and [w for w in _key_words(local[0]["name"]) if w != "station"] == cleaned
    if local and not alias and (_station_intent(query) or exact_local):
        # An alias ('penn station' -> Pennsylvania Station) names a terminal,
        # not the subway station of a similar name, so it keeps priority.
        results = merge(local, results)
    elif local and (not results or not good_match(results, query)):
        results = merge(results, local)
    # An area/park matching only the area part of "business + area" text is the
    # wrong destination, never the top answer.
    results = _drop_area_suffix_matches(results, query)
    if not full and not (corrected and results) and not good_match(results, query) and len(query.split()) >= 2 \
            and not (_station_intent(query) and local):
        # "Shake Shack Madison Square Park", "MTA headquarters 2 Broadway", "pizza near Union Sq":
        # find the place, then the business near it.
        split = search_name_near_place(query, near=near, report=report)
        if split:
            results = merge(split, _drop_area_suffix_matches(results, query))
            corrected = None
    if not results and failed == (2 if corrected else 1):
        # Every provider failed: say whether they timed out or are down, never "no places".
        kind = "timeout" if "timeout" in report.values() else "outage"
        response = JsonResponse({"error": "Address search is unavailable right now.", "status": kind,
                                 "providers": report, "results": []}, status=503)
        response["Retry-After"] = "10"
        return response
    source = "© OpenStreetMap contributors" if full else "NYC GeoSearch (NYC Planning) · © OpenStreetMap contributors"
    degraded = sorted(name for name, state in report.items() if state in ("timeout", "error", "paused"))
    payload = {"results": add_transit_access([dict(p) for p in results[:MAX_RESULTS]]), "source": source,
               "status": "ok" if results else "no_match"}
    if degraded and not results:
        payload["status"] = "no_match_partial"  # some providers were down: the place may still exist
    if degraded:
        payload["degraded"] = degraded
    if corrected and results:
        payload["corrected"] = corrected
    split = next((p.pop("split") for p in payload["results"] if p.get("split")), None)
    if split:
        payload["split"] = split  # the browser also looks for the business near the place
    response = JsonResponse(payload)
    # Personalised by `near`, and an empty or degraded answer should be retried soon.
    response["Cache-Control"] = "public, max-age=3600" if results and not degraded and not near else "private, max-age=60"
    return response
