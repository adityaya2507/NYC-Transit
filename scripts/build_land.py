"""Build myapp/data/land.json: NYC's land masses, for "is this bike ride across water?" (IN-09, Account 3 on #45).

Input: NYC Department of City Planning's Borough Boundaries (clipped to shoreline), as GeoJSON in WGS84,
for example the copy at https://raw.githubusercontent.com/dwillis/nyc-maps/master/boroughs.geojson
(NYC Open Data, dataset 7t3b-ywvw). Parts of boroughs that touch (Brooklyn and Queens on Long Island;
the Bronx and Marble Hill) become one land mass; islets under ~0.02 km2 are dropped.

Dev-only dependency: shapely (pip install shapely). Usage:
    python scripts/build_land.py boroughs.geojson myapp/data/land.json
"""
import json
import sys

from shapely.geometry import shape
from shapely.ops import unary_union

MERGE_DEG = 0.0002  # ~20 m: borough borders that meet on land
MIN_AREA_DEG2 = 2e-6  # ~0.02 km2
SIMPLIFY_DEG = 0.0002  # ~20 m


def ring(coords):
    return [[round(x, 5), round(y, 5)] for x, y in coords]


def main(src, dst):
    features = json.load(open(src))["features"]
    parts = [p for f in features for p in shape(f["geometry"]).geoms]
    masses = sorted(unary_union([p.buffer(MERGE_DEG) for p in parts]).geoms, key=lambda m: -m.area)
    out = []
    for m in masses:
        if m.area < MIN_AREA_DEG2:
            continue
        s = m.simplify(SIMPLIFY_DEG, preserve_topology=True)
        x0, y0, x1, y1 = s.bounds
        out.append({"bbox": [round(x0, 5), round(y0, 5), round(x1, 5), round(y1, 5)],
                    "outer": ring(s.exterior.coords), "holes": [ring(h.coords) for h in s.interiors]})
    json.dump({"source": "NYC Department of City Planning, Borough Boundaries (clipped to shoreline), NYC Open Data 7t3b-ywvw",
               "built_by": "scripts/build_land.py", "coordinates": "[lon, lat]", "masses": out},
              open(dst, "w"), separators=(",", ":"))
    print(len(out), "land masses")


if __name__ == "__main__":
    main(*sys.argv[1:3])
