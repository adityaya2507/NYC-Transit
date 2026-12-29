"""Walking routes with turn-by-turn steps, for the first and last parts of a door-to-door trip.

GET /api/walk/?from=40.7614,-73.9776&to=40.7600,-73.9801

Routes come from the FOSSGIS public OSRM server's foot profile
(https://routing.openstreetmap.de, OpenStreetMap data). It is free and needs no key, under a
fair-use policy: at most one request a second, a real User-Agent, no bulk use, and the map's
attribution plus a "fix the map" link shown with the route. So this module:
- only routes inside the New York City area, and only walks up to MAX_WALK_KM,
- sends at most one request a second from the whole server (queued, never bursts),
- caches answers (the same entrance-to-address walks repeat a lot),
- limits each visitor to RATE_LIMIT walks a minute.

If the router can't be reached in time, the answer is an *estimate* (straight line times a
detour factor, no steps) and says so: `"estimated": true, "source": "estimate"`. It never
pretends an estimate is a routed walk.

Two walks are refused instead of answered: one the router can't confirm that would cross water (503,
`across_water`, may work later), and one that would leave a JFK terminal on foot (404, `no_walk`, never works).

A routed answer isn't trusted blindly either (A2-23, Account 4's A4-03 audit, Codex on the safety candidate): a route
with a step that isn't on foot (a ferry, a train), or one whose line starts or ends more than MAX_SNAP_M from the asked
point, is refused, alternatives included. A refused best route is treated like a router failure: a same-land estimate,
or `across_water` across water. A refused route is never cached.

Every answer is counted for /ops/metrics/ (walk_routed, walk_estimated, walk_busy): in memory,
written to the daily counters at most every COUNT_FLUSH_SECONDS, off the request thread.
"""
import json
import math
import threading
import time
import urllib.request
from collections import Counter, OrderedDict

from django.core.cache import cache
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from . import airtrain, landmass
from .geocode import NYC_BBOX, client_ip_bucket
from .httpfetch import read_capped

OSRM_FOOT_URL = "https://routing.openstreetmap.de/routed-foot/route/v1/driving/"  # OSRM ignores the profile name; the server is the foot one
USER_AGENT = "NYC-Transit-Hub (student project; https://github.com/adityaya2507/NYC-Transit)"
ATTRIBUTION = "Walking directions: © OpenStreetMap contributors, routed by FOSSGIS (routing.openstreetmap.de)"
FIX_THE_MAP = "https://www.openstreetmap.org/fixthemap"
TIMEOUT_SECONDS = 6
GAP_SECONDS = 1.05  # the server's policy: at most one request a second
MAX_WAIT_SECONDS = 4  # don't queue a visitor behind others for longer than this; estimate instead
MAX_WALK_KM = 5.0
WALK_KMH = 4.8
DETOUR = 1.25  # streets aren't straight lines (only for estimates)
CACHE_SIZE = 2000
CACHE_SECONDS = 7 * 24 * 3600
RATE_LIMIT = 40
RATE_WINDOW_SECONDS = 60
COORD_DECIMALS = 5  # route geometry and turn points
KEY_DECIMALS = 4  # ~10 m: requests this close share one route (and one call to the shared router)
COUNT_FLUSH_SECONDS = 60  # how often the walk counters are written to the database
FAILURES_TO_PAUSE = 3  # after this many failures in a row...
PAUSE_SECONDS = 60  # ...answer with estimates for a minute instead of piling onto a struggling router

_answers = OrderedDict()
_lock = threading.Lock()  # serialises calls to the router (held while waiting for it)
_cache_lock = threading.Lock()
_last = [0.0]
_inflight = {}  # key -> threading.Event: identical requests wait for the first one's answer
_health = {"failures": 0, "paused_until": 0.0}
_tally = Counter()  # walk_routed / walk_estimated / walk_busy since the last flush
_tally_lock = threading.Lock()
_flushed = [time.time()]


class RouterBusy(TimeoutError):
    """We didn't ask the shared router (queue too long, or paused after failures)."""


def _flush():
    """Write the walk counters to today's DailyCount rows. Never raises.

    Best effort: a count that can't be written (database down) goes back into the tally for the next
    flush; counts already written aren't repeated. Still lost: up to COUNT_FLUSH_SECONDS of counts on a
    restart, deploy, free-plan sleep or shutdown (there's no final flush)."""
    with _tally_lock:
        pending = dict(_tally)
        _tally.clear()
    from django.db import connection
    try:
        from .feedback import count
        for name in list(pending):
            count(name, n=pending[name])
            del pending[name]  # written: never replay it
    except Exception:  # counting must never break walking directions
        with _tally_lock:
            _tally.update(pending)  # not written: try again next time
    finally:
        try:
            connection.close()  # this runs on its own thread: don't leave its connection open
        except Exception:
            pass


def note(event):
    """Count one walk answer; every COUNT_FLUSH_SECONDS, write the counts in the background."""
    with _tally_lock:
        _tally[event] += 1
        due = time.time() - _flushed[0] >= COUNT_FLUSH_SECONDS
        if due:
            _flushed[0] = time.time()
    if due:
        threading.Thread(target=_flush, daemon=True).start()


def km_between(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def parse_point(text):
    try:
        lat, lon = (float(x) for x in text.split(","))
    except (ValueError, AttributeError):
        return None
    west, south, east, north = NYC_BBOX
    if not (south - 0.05 <= lat <= north + 0.05 and west - 0.05 <= lon <= east + 0.05):
        return None
    return round(lat, KEY_DECIMALS), round(lon, KEY_DECIMALS)


class AcrossWater(Exception):
    """No routed walk, and the straight line we'd estimate crosses water (A2-19, Codex on #270)."""


def estimate(a, b):
    """A straight-line guess, only between points on one piece of land: Jersey City -> WTC or Governors Island
    -> Whitehall is no walk at all, and a bridge's footpath is nowhere near the straight line (AcrossWater)."""
    if landmass.reach(a, b) != landmass.SAME:
        raise AcrossWater
    km = km_between(a, b) * DETOUR
    return {
        "estimated": True, "source": "estimate",
        "distance_m": round(km * 1000), "duration_s": round(km / WALK_KMH * 3600),
        "geometry": [list(a), list(b)], "steps": [],
    }


def fetch(a, b):
    """Raw OSRM foot route (network call), spaced at least GAP_SECONDS from the last one."""
    url = f"{OSRM_FOOT_URL}{a[1]},{a[0]};{b[1]},{b[0]}?overview=full&geometries=geojson&steps=true&alternatives=true"
    if time.time() < _health["paused_until"]:
        raise RouterBusy("walking router paused after failures")
    deadline = time.time() + MAX_WAIT_SECONDS
    # One at a time, the whole server; a visitor never queues longer than MAX_WAIT_SECONDS.
    if not _lock.acquire(timeout=MAX_WAIT_SECONDS):
        raise RouterBusy("walking router busy")
    try:
        wait = GAP_SECONDS - (time.time() - _last[0])
        if wait > 0:
            if time.time() + wait > deadline:
                raise RouterBusy("walking router busy")
            time.sleep(wait)
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                data = json.loads(read_capped(response))
            _health["failures"] = 0
            return data
        except Exception:
            _health["failures"] += 1
            if _health["failures"] >= FAILURES_TO_PAUSE:
                _health["paused_until"] = time.time() + PAUSE_SECONDS
                _health["failures"] = 0
            raise
        finally:
            _last[0] = time.time()
    finally:
        _lock.release()


MAX_ALTERNATIVES = 2
ALTERNATIVE_MAX_EXTRA = 1.3  # other ways at most 30% longer than the best are worth showing
WALKING_MODE = "walking"  # OSRM's mode for a step on foot; the foot profile also has "ferry" (and "train")
MAX_SNAP_M = 250  # a route whose line starts or ends further than this from the asked point isn't that walk (A4-03)


class RouteRejected(ValueError):
    """The router answered, but not with a walk between the asked points (A2-23). Handled like a router failure."""


def route_problem(route, a=None, b=None):
    """Why this OSRM route isn't a walk from a to b, or None if it is. A step with no mode is taken as on foot (the
    public router always names it); a step with any other mode is refused. a/b None skips the ends check."""
    for leg in route.get("legs", []):
        for step in leg.get("steps", []):
            mode = step.get("mode", WALKING_MODE)
            if mode != WALKING_MODE:
                return f"not on foot: {mode}"
    coords = route.get("geometry", {}).get("coordinates", [])
    if not coords:
        return "no line"
    for asked, (lon, lat) in ((a, coords[0]), (b, coords[-1])):
        if asked is not None and km_between(asked, (lat, lon)) * 1000 > MAX_SNAP_M:
            return "end moved too far"
        # some channels are narrower than MAX_SNAP_M (the East River beside Roosevelt Island, ~130 m): the end must also
        # be on the asked point's own shore (Account 2 and Codex on #287)
        if asked is not None and landmass.reach(asked, (lat, lon)) != landmass.SAME:
            return "end moved across water"
    return None


def simplify_route(data, a=None, b=None):
    """OSRM response -> what the app needs: distance, time, the line to draw, and the steps,
    plus up to two reasonable other ways ("alternatives") from the same answer. Every route is checked first
    (route_problem): a refused best route raises RouteRejected; a refused alternative is dropped."""
    if data.get("code") != "Ok" or not data.get("routes"):
        raise ValueError(data.get("code") or "no route")
    problem = route_problem(data["routes"][0], a, b)
    if problem:
        raise RouteRejected(problem)
    best = _one_route(data["routes"][0])
    others = [_one_route(r) for r in data["routes"][1:1 + MAX_ALTERNATIVES] if not route_problem(r, a, b)]
    best["alternatives"] = [o for o in others if o["duration_s"] <= best["duration_s"] * ALTERNATIVE_MAX_EXTRA]
    return best


def _one_route(route):
    steps = []
    for leg in route.get("legs", []):
        for step in leg.get("steps", []):
            maneuver = step.get("maneuver", {})
            loc = maneuver.get("location") or [None, None]
            steps.append({
                "type": maneuver.get("type", ""),
                "modifier": maneuver.get("modifier", ""),
                "name": step.get("name", ""),
                "distance_m": round(step.get("distance", 0)),
                "duration_s": round(step.get("duration", 0)),
                "at": [round(loc[1], COORD_DECIMALS), round(loc[0], COORD_DECIMALS)] if loc[0] is not None else None,
            })
    coords = route.get("geometry", {}).get("coordinates", [])
    return {
        "estimated": False, "source": "osrm-foot",
        "distance_m": round(route.get("distance", 0)), "duration_s": round(route.get("duration", 0)),
        "geometry": [[round(lat, COORD_DECIMALS), round(lon, COORD_DECIMALS)] for lon, lat in coords],
        "steps": steps,
    }


def walk(a, b):
    """A walking route from a to b ((lat, lon) each): routed if we can, otherwise an estimate."""
    if landmass.reach(a, b) is None:
        # open water and no footpath bridge: no walk exists, so neither a cached nor a fresh routed answer is one, however
        # clean it looks (Governors Island -> the Battery; Account 2 and Codex on #287). Footpath bridges stay open.
        raise AcrossWater
    key = (a, b)
    now = time.time()
    with _cache_lock:
        hit = _answers.get(key)
        if hit and now - hit[0] < CACHE_SECONDS:
            note("walk_routed")
            return hit[1]
        waiting = _inflight.get(key)
        if waiting is None:
            _inflight[key] = threading.Event()
    if waiting is not None:  # someone is already asking the router for this exact walk
        waiting.wait(MAX_WAIT_SECONDS + TIMEOUT_SECONDS)
        with _cache_lock:
            hit = _answers.get(key)
            if hit and time.time() - hit[0] >= CACHE_SECONDS:
                hit = None  # the first caller's refresh failed: an expired route is no answer (Codex, #270)
        note("walk_routed" if hit else "walk_estimated")
        return hit[1] if hit else estimate(a, b)
    try:
        try:
            result = simplify_route(fetch(a, b), a, b)
        except RouterBusy:
            note("walk_busy")
            return estimate(a, b)
        except (OSError, ValueError, KeyError, TimeoutError):  # RouteRejected is a ValueError: never cached either
            note("walk_estimated")
            return estimate(a, b)  # not cached: try the router again next time
        note("walk_routed")
        with _cache_lock:
            _answers[key] = (now, result)
            _answers.move_to_end(key)
            while len(_answers) > CACHE_SIZE:
                _answers.popitem(last=False)
        return result
    finally:
        with _cache_lock:
            _inflight.pop(key).set()


def _over_limit(request):
    bucket = f"walk:{client_ip_bucket(request)}:{int(time.time() // RATE_WINDOW_SECONDS)}"
    count = cache.get(bucket, 0) + 1
    cache.set(bucket, count, RATE_WINDOW_SECONDS)
    return count > RATE_LIMIT


@require_GET
def walk_api(request):
    a, b = parse_point(request.GET.get("from", "")), parse_point(request.GET.get("to", ""))
    if not a or not b:
        return JsonResponse({"error": "from and to must be lat,lon in New York City."}, status=400)
    if km_between(a, b) > MAX_WALK_KM:
        return JsonResponse({"error": "That's too far to walk."}, status=400)
    if airtrain.no_walk(a, b):
        # Before the cache, the router and the estimate: none of them knows that the airport's roads aren't for walking
        # (CL-70). 404, not 503: this isn't an outage, so there's nothing to retry and no saved copy to fall back on.
        response = JsonResponse({"error": "There's no walking path here: the JFK terminals are reached by the AirTrain.",
                                 "no_walk": True}, status=404)
        response["Cache-Control"] = "no-store"
        return response
    try:
        if _over_limit(request):
            note("walk_busy")
            result = estimate(a, b)
            result["warning"] = "Too many walking routes asked for; showing an estimate."
        else:
            result = walk(a, b)
    except AcrossWater:
        # Nothing to show rather than a line across the river: the page says it couldn't plan the walk. Not cached.
        response = JsonResponse({"error": "No walking route right now, and this one can't be estimated: it crosses water.",
                                 "across_water": True}, status=503)
        response["Cache-Control"] = "no-store"
        return response
    result["attribution"] = ATTRIBUTION
    result["fix_the_map"] = FIX_THE_MAP
    response = JsonResponse(result)
    response["Cache-Control"] = "public, max-age=86400" if not result["estimated"] else "no-store"
    return response
