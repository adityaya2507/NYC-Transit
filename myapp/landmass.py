"""Which piece of land a point is on, so a bike ride is never drawn straight across a river (IN-09, Account 3 on #45).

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
