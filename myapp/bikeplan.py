"""Citi Bike door to door (IN-09 stage 2): walk to a dock with a bike, ride, walk from a dock with room.

Availability is Citi Bike's own live GBFS feed (citibike.py): a dock counts only when it is installed,
renting or returning, and reported within the last 15 minutes. If the live status can't be read, no bike
trip is offered: an old count is never shown as current.

Riding time is an estimate: straight-line distance between the docks times a street detour, at a
steady city cycling speed (there's no bike router yet; IN-12 prototypes Valhalla). The answer says so.

Price (help.citibikenyc.com "Single ride", checked 23 Dec 2026): $4.99 for up to 30 minutes on a
classic bike, $0.41 a minute after; members ride classic bikes free for 45 minutes. Because the price
depends on membership, it is a note beside the trip, never added to a total.
"""
from django.http import JsonResponse
from django.views.decorators.http import require_GET

from . import citibike, landmass

DOCK_RADIUS_M = 500  # docks this close to the start or end are worth walking to
MIN_TRIP_M = 600  # shorter than this: just walk
MAX_TRIP_M = 10_000  # longer than this: not offered (a 45+ minute ride)
DETOUR = 1.3  # streets are longer than a straight line
BIKE_KM_PER_H = 12.0  # a steady city pace on a classic bike
WALK_M_PER_MIN = 80
SINGLE_RIDE = 4.99
SINGLE_RIDE_MINUTES = 30
OVERAGE_PER_MIN = 0.41
PRICE_SOURCE = "https://help.citibikenyc.com/hc/en-us/articles/360032340371-Single-ride"
PRICE_CHECKED = "2026-12-23"
# E-bikes cost more (a per-minute charge on top), and we haven't been able to re-check the exact rate here, so
# the card says so and links Citi Bike's own page rather than quoting a number (Account 3 on #45).
EBIKE_PRICE_SOURCE = "https://citibikenyc.com/pricechange2026"


def _pick(docks, ok, near_point):
    """The nearest dock with live, trustworthy counts that passes `ok`, on the same land as `near_point`
    (a dock 300 m away across the river is not a short walk)."""
    return next((d for d in docks if d.get("known") and ok(d)
                 and landmass.same_land(near_point, (d["lat"], d["lon"]))), None)


def _walk(metres):
    return max(1, round(metres / WALK_M_PER_MIN))


def plan(start, goal, now=None):
    """{"ok", ...} for a Citi Bike trip from point `start` to point `goal` ((lat, lon) each).

    ok=False carries a reason: too_short, too_far, across_water, live_status_unavailable, no_bikes_near_start,
    no_docks_near_end."""
    straight = citibike.metres(start, goal)
    if straight < MIN_TRIP_M:
        return {"ok": False, "reason": "too_short"}
    if straight > MAX_TRIP_M:
        return {"ok": False, "reason": "too_far"}
    # The ride time is a straight line times DETOUR, so it is only honest on one piece of land: Hunters Point to
    # E 34 St or Jersey City to Battery Park City goes the long way round by a bridge, or can't be ridden at all.
    # Until there's a real bike router, no ride across water (Account 3 on #45).
    if not landmass.same_land(start, goal):
        return {"ok": False, "reason": "across_water"}
    # every dock in the walk radius, not just the nearest 10: those can all be empty (Copilot #117)
    here = citibike.near(start, DOCK_RADIUS_M, limit=citibike.MAP_MAX_RESULTS, now=now)
    if not here["ok"]:
        return {"ok": False, "reason": "live_status_unavailable"}
    there = citibike.near(goal, DOCK_RADIUS_M, limit=citibike.MAP_MAX_RESULTS, now=now)
    if not there["ok"]:
        return {"ok": False, "reason": "live_status_unavailable"}
    # Every nearby dock's report is too old or missing: that's no live status, not "no bikes" or "full" (Codex on #45).
    for area in (here, there):
        if area["stations"] and not any(d.get("known") for d in area["stations"]):
            return {"ok": False, "reason": "live_status_unavailable", "checked": len(area["stations"])}
    take = _pick(here["stations"], lambda d: d.get("renting") and d.get("bikes", 0) > 0, start)
    if take is None:
        return {"ok": False, "reason": "no_bikes_near_start", "checked": len(here["stations"])}
    leave = _pick(there["stations"], lambda d: d.get("returning") and d.get("docks", 0) > 0 and d["id"] != take["id"], goal)
    if leave is None:
        return {"ok": False, "reason": "no_docks_near_end", "checked": len(there["stations"])}
    ride_m = citibike.metres((take["lat"], take["lon"]), (leave["lat"], leave["lon"])) * DETOUR
    ride_min = max(1, round(ride_m / 1000 / BIKE_KM_PER_H * 60))
    walk_to, walk_from = _walk(take["metres"]), _walk(leave["metres"])
    dock = lambda d: {"id": d["id"], "name": d["name"], "lat": d["lat"], "lon": d["lon"]}
    legs = [
        {"kind": "walk", "to": dock(take), "minutes": walk_to, "metres": take["metres"]},
        {"kind": "ride", "mode": "bike", "route": "citibike", "from": dock(take), "to": dock(leave),
         "minutes": ride_min, "metres": round(ride_m), "estimated": True,
         "shape": [[take["lat"], take["lon"]], [leave["lat"], leave["lon"]]]},
        {"kind": "walk", "from": dock(leave), "minutes": walk_from, "metres": leave["metres"], "final": True},
    ]
    over = max(0, ride_min - SINGLE_RIDE_MINUTES)
    ebikes, classic = take.get("ebikes"), take.get("classic")
    ebike_only = classic == 0 and bool(ebikes)  # the classic price doesn't apply to anything you can take
    return {
        "ok": True, "legs": legs, "minutes": walk_to + ride_min + walk_from, "estimated": True,
        "start_dock": {**dock(take), "bikes": take["bikes"], "ebikes": take.get("ebikes"), "classic": take.get("classic"),
                       "age_seconds": take["age_seconds"]},
        "end_dock": {**dock(leave), "docks": leave["docks"], "age_seconds": leave["age_seconds"]},
        "price": {"single_ride": SINGLE_RIDE, "includes_minutes": SINGLE_RIDE_MINUTES, "overage_per_min": OVERAGE_PER_MIN,
                  "over_minutes": over, "members": "classic rides up to 45 minutes included",
                  "source": PRICE_SOURCE, "checked": PRICE_CHECKED, "in_total": False,
                  "ebike_only": ebike_only, "ebikes_here": bool(ebikes),
                  "ebike_source": EBIKE_PRICE_SOURCE if ebikes else None},
        "attribution": citibike.ATTRIBUTION, "license_url": citibike.LICENSE_URL,
    }


def _point(get, lat_key, lon_key):
    try:
        lat, lon = float(get[lat_key]), float(get[lon_key])
    except (KeyError, TypeError, ValueError):
        return None
    south, west, north, east = citibike.NYC_BOX
    return (lat, lon) if south <= lat <= north and west <= lon <= east else None


@require_GET
def bike_trip_api(request):
    """GET /api/bike-trip/?from_lat=&from_lon=&to_lat=&to_lon= -> a Citi Bike trip, or why there isn't one."""
    start, goal = _point(request.GET, "from_lat", "from_lon"), _point(request.GET, "to_lat", "to_lon")
    if start is None or goal is None:
        return JsonResponse({"error": "Give from_lat, from_lon, to_lat and to_lon inside New York City."}, status=400)
    try:
        result = plan(start, goal)
    except Exception:  # noqa: BLE001 - a bike suggestion is a bonus; never an error page
        result = {"ok": False, "reason": "live_status_unavailable"}
    response = JsonResponse(result)
    response["Cache-Control"] = "no-store"  # live counts
    return response
