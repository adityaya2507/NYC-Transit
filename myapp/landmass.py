"""Which piece of land a point is on, so a bike ride is never drawn straight across a river (IN-09, Account 3 on #45),
and a walk to or from a station never crosses open water (A2-19, Gemini's C12/C14 on #3).

Data: myapp/data/land.json, built by scripts/build_land.py from NYC City Planning's shoreline-clipped
Borough Boundaries. Brooklyn and Queens are one mass (Long Island), Manhattan another, the Bronx another,
Roosevelt Island, Governors Island, Staten Island and the rest their own. Everything outside NYC (Jersey
City, Hoboken) counts as one more mass, "outside".
"""
import json
from functools import lru_cache
from pathlib import Path

LAND = Path(__file__).resolve().parent / "data" / "land.json"
OUTSIDE = "outside"
SHORE_NUDGE_DEG = 0.0008  # ~70-90 m: a dock on a pier or at the water's edge still counts as that shore
# Points on the masses that meet the land outside the city: the Bronx (Westchester), Brooklyn and Queens, and the
# Rockaways (both Nassau). From outside the city you can walk to these; Manhattan, Staten Island and the islands
# are across water from it (the Hudson, the Arthur Kill, the harbour). Points, not indexes, so a rebuilt land.json
# still works.
MAINLAND_POINTS = ((40.8500, -73.8800), (40.7300, -73.8000), (40.6000, -73.7600))
# Outside the city, west of this and south of the state line is New Jersey, across the Hudson, the Kill van Kull or
# the Arthur Kill from every part of New York City; the rest is Westchester and Nassau. (South of 41 N the Hudson
# runs west of the Bronx-Yonkers shore at about -73.91 and New Jersey's shore is west of -73.93. Further north the
# Hudson Line's stations are west of -73.92 too, but in New York.)
NEW_JERSEY_WEST_OF_LON = -73.92
NEW_JERSEY_SOUTH_OF_LAT = 40.99
NEW_JERSEY = "new_jersey"
# A rider's point a little off the simplified shoreline (Tottenville's tip, St George's waterfront) is still that
# shore: look this much further out (~130 m, ~200 m) before calling it outside the city. The narrowest water to New
# Jersey, the Kill van Kull, is ~300 m wide.
WALK_SHORE_NUDGES_DEG = (0.0016, 0.0024)
_COMPASS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


@lru_cache(maxsize=1)
def _masses():
    return json.loads(LAND.read_text())["masses"]


def _inside(lon, lat, ring):
    hit = False
    j = len(ring) - 1
    for i in range(len(ring)):
        xi, yi = ring[i]
        xj, yj = ring[j]
        if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def _exact(lat, lon):
    for index, m in enumerate(_masses()):
        x0, y0, x1, y1 = m["bbox"]
        if x0 <= lon <= x1 and y0 <= lat <= y1 and _inside(lon, lat, m["outer"]) \
                and not any(_inside(lon, lat, h) for h in m["holes"]):
            return index
    return None


def mass(point):
    """An index into the land masses for (lat, lon), or OUTSIDE when it isn't in New York City."""
    lat, lon = point
    found = _exact(lat, lon)
    if found is not None:
        return found
    d = SHORE_NUDGE_DEG
    for dlat, dlon in ((d, 0), (-d, 0), (0, d), (0, -d), (d, d), (d, -d), (-d, d), (-d, -d)):
        found = _exact(lat + dlat, lon + dlon)
        if found is not None:
            return found
    return OUTSIDE


def same_land(a, b):
    """True when you can get from a to b without crossing water."""
    return mass(a) == mass(b)


@lru_cache(maxsize=16384)
def _mass_of(lat, lon):
    """mass(), with "outside" split into New Jersey and the rest (Westchester, Nassau)."""
    found = mass((lat, lon))
    for d in WALK_SHORE_NUDGES_DEG if found == OUTSIDE else ():
        found = next((m for m in (_exact(lat + dlat * d, lon + dlon * d) for dlat, dlon in _COMPASS) if m is not None), OUTSIDE)
        if found != OUTSIDE:
            break
    return NEW_JERSEY if found == OUTSIDE and lon < NEW_JERSEY_WEST_OF_LON and lat < NEW_JERSEY_SOUTH_OF_LAT else found


# Land masses joined by a bridge or path you can walk (pairs of points, one on each). A walk over one is used only
# when the start's own land has no stop at all (City Island, Fort Lee), because the straight line we measure
# doesn't follow the bridge: from Long Island City, Manhattan's stations are "close" only as the crow flies.
BRIDGED_POINTS = (
    ((40.8000, -73.9400), (40.8500, -73.8800)),  # Manhattan - the Bronx (Harlem River bridges)
    ((40.8000, -73.9400), (40.7300, -73.8000)),  # Manhattan - Brooklyn/Queens (Brooklyn, Manhattan, Williamsburg, Queensboro)
    ((40.7616, -73.9493), (40.7300, -73.8000)),  # Roosevelt Island - Queens (Roosevelt Island Bridge)
    ((40.8468, -73.7868), (40.8500, -73.8800)),  # City Island - the Bronx (City Island Bridge)
    ((40.6084, -73.8160), (40.7300, -73.8000)),  # Broad Channel - Queens (Cross Bay Bridge, north)
    ((40.6084, -73.8160), (40.6000, -73.7600)),  # Broad Channel - the Rockaways (Cross Bay Bridge, south)
    ((40.6000, -73.7600), (40.7300, -73.8000)),  # the Rockaways - Brooklyn (Marine Parkway Bridge)
)
GWB_NJ_NORTH_OF_LAT = 40.84  # Fort Lee: the George Washington Bridge's footpath reaches Manhattan
MANHATTAN_POINT = (40.8000, -73.9400)
SAME, BRIDGED = 0, 1


@lru_cache(maxsize=1)
def _open_to_outside():
    return frozenset(_mass_of(*p) for p in MAINLAND_POINTS)


@lru_cache(maxsize=1)
def _bridges():
    return frozenset(frozenset((_mass_of(*a), _mass_of(*b))) for a, b in BRIDGED_POINTS)


def reach(a, b):
    """How a walk from a to b (each (lat, lon)) gets across: SAME (one piece of land, or the city's edge to
    Westchester or Nassau), BRIDGED (over a bridge with a footpath), or None (open water: not a walk)."""
    ma, mb = _mass_of(*a), _mass_of(*b)
    if ma == mb:
        return SAME
    if OUTSIDE in (ma, mb) and (mb if ma == OUTSIDE else ma) in _open_to_outside():
        return SAME
    if frozenset((ma, mb)) in _bridges():
        return BRIDGED
    if NEW_JERSEY in (ma, mb) and _mass_of(*MANHATTAN_POINT) in (ma, mb):
        north = a if ma == NEW_JERSEY else b
        return BRIDGED if north[0] >= GWB_NJ_NORTH_OF_LAT else None
    return None


def walkable(a, b):
    """True when walking from a to b needn't cross open water (it may need a bridge). Says nothing about distance."""
    return reach(a, b) is not None


def nearest_shore(point, candidates, where):
    """The candidates (any items) on the same land as `point`, or if there are none, those over a bridge.
    `where(item)` gives an item's (lat, lon). Order is kept."""
    tiers = {SAME: [], BRIDGED: []}
    for item in candidates:
        how = reach(point, where(item))
        if how is not None:
            tiers[how].append(item)
    return tiers[SAME] or tiers[BRIDGED]
