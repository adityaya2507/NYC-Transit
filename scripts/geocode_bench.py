"""IN-13 / D-010 stage 2: self-hosted geocoders on a NYC extract against the public servers the app uses.

Run by .github/workflows/geocode-bench.yml after it imports New York City into Nominatim (and builds
Photon from it). For every case in e2e/search_cases.json: is the top result right, and how long did it take.
Cases are [query, key, lat, lon, group] with an optional sixth element, a per-case radius in km:
- with a point: right when the top result lies within the radius of it (proximity only: unlike the app's
  gate in e2e/search_suite.py, the name isn't checked, so these scores aren't comparable with that gate);
- with no point (chains): right when the top result's name or address contains the key;
- negative (empty key, no point): right when nothing inside NYC comes back.
Public servers are asked politely: at most one request a second each, with a User-Agent (Nominatim's
usage policy; Photon is a fair-use service), and only when asked for (PUBLIC_ENGINES=1). Measures only.
"""
import collections
import json
import math
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request

CASES = json.load(open(os.path.join(os.path.dirname(__file__), "..", "e2e", "search_cases.json")))
RADIUS_KM = CASES.get("radius_km", 1.0)
PUBLIC_GAP_S = 1.1  # at most one request a second to a public server
NYC_BOX = (40.48, 40.93, -74.27, -73.68)  # south, north, west, east: myapp/geocode.NYC_BBOX (a test keeps them equal)
UA = {"User-Agent": "nyc-transit-class-project (geocoder benchmark, CI)"}
_S, _N, _W, _E = NYC_BOX
# One set of bounds, written the way each server reads it (as myapp/geocode.py and place-search.js do):
NOMINATIM_VIEWBOX = f"{_W},{_N},{_E},{_S}"  # left, top, right, bottom
PHOTON_BBOX = f"{_W},{_S},{_E},{_N}"  # min lon, min lat, max lon, max lat
SELF_HOSTED = {
    "nominatim (self-hosted)": ("nominatim", os.environ.get("NOMINATIM_LOCAL", "http://127.0.0.1:8080"), 0.0),
    "photon (self-hosted)": ("photon", os.environ.get("PHOTON_LOCAL", "http://127.0.0.1:2322"), 0.0),
}
PUBLIC = {
    "nominatim (public)": ("nominatim", "https://nominatim.openstreetmap.org", PUBLIC_GAP_S),
    "photon (public)": ("photon", "https://photon.komoot.io", PUBLIC_GAP_S),
}
ENGINES = {**SELF_HOSTED, **PUBLIC}


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def ask(kind, base, query):
    """(top result or None, ms). A result is {"point": (lat, lon), "text": name and address}."""
    if kind == "nominatim":
        url = f"{base}/search?" + urllib.parse.urlencode({"q": query, "format": "jsonv2", "limit": 1, "viewbox": NOMINATIM_VIEWBOX, "bounded": 1})
    else:
        url = f"{base}/api/?" + urllib.parse.urlencode({"q": query, "limit": 1, "lat": 40.73, "lon": -73.94, "bbox": PHOTON_BBOX})
    started = time.perf_counter()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as response:
        data = json.loads(response.read())
    ms = (time.perf_counter() - started) * 1000
    if kind == "nominatim":
        if not data:
            return None, ms
        top = data[0]
        return {"point": (float(top["lat"]), float(top["lon"])), "text": top.get("display_name") or top.get("name") or ""}, ms
    feats = data.get("features") or []
    if not feats:
        return None, ms
    lon, lat = feats[0]["geometry"]["coordinates"][:2]
    props = feats[0].get("properties") or {}
    text = " ".join(str(props.get(k) or "") for k in ("name", "housenumber", "street", "city", "district", "state"))
    return {"point": (lat, lon), "text": text}, ms


def in_nyc(point):
    south, north, west, east = NYC_BOX
    return south <= point[0] <= north and west <= point[1] <= east


def norm(text):
    return " ".join("".join(c.lower() if c.isalnum() else " " for c in text).split())


def is_right(case, result):
    """Is the top result right for this case (see the module docstring)."""
    query, key, lat, lon, group = case[:5]
    radius = case[5] if len(case) > 5 and case[5] else RADIUS_KM
    if not key and lat is None:  # negative
        return result is None or not in_nyc(result["point"])
    if result is None:
        return False
    if lat is None:  # chain: any branch counts
        return norm(key) in norm(result["text"])
    return km(result["point"], (lat, lon)) <= radius


def percentile(values, share):
    """Nearest-rank percentile (share in 0-1) of a non-empty list."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def run(engines, cases, ask=ask, sleep=time.sleep):
    """{engine: {"hits", "n", "errors", "p50", "p95", "by_kind"}} for the given cases."""
    results = {}
    for name, (kind, base, gap) in engines.items():
        hits, by_kind, times, errors = 0, collections.defaultdict(lambda: [0, 0]), [], 0
        for case in cases:
            query, category = case[0], case[4]
            try:
                result, ms = ask(kind, base, query)
                times.append(ms)
                ok = is_right(case, result)
            except Exception:  # noqa: BLE001 - a failed request counts as a miss and an error
                errors += 1
                ok = False
            hits += ok
            by_kind[category][0] += ok
            by_kind[category][1] += 1
            sleep(gap)
        results[name] = {"hits": hits, "n": len(cases), "errors": errors,
                         "p50": statistics.median(times) if times else None,
                         "p95": percentile(times, 0.95) if times else None, "by_kind": dict(by_kind)}
    return results


def render(results, n):
    kinds = sorted({k for r in results.values() for k in r["by_kind"]})
    lines = [f"### Geocoders on {n} NYC search cases (proximity-only for cases with a point: within {RADIUS_KM} km or the case radius; chains by name; negatives find nothing in NYC; not the app gate)", "",
             "| Engine | Found | p50 ms | p95 ms | Errors |", "|---|---|---|---|---|"]
    for name, r in results.items():
        p50 = "—" if r["p50"] is None else f"{r['p50']:.0f}"
        p95 = "—" if r["p95"] is None else f"{r['p95']:.0f}"
        found = f"{r['hits']}/{r['n']} ({r['hits'] / r['n']:.0%})" if r["n"] else "0/0"
        lines.append(f"| {name} | {found} | {p50} | {p95} | {r['errors']} |")
    lines += ["", "| Kind | " + " | ".join(results) + " |", "|---|" + "---|" * len(results)]
    for k in kinds:
        lines.append(f"| {k} | " + " | ".join(f"{r['by_kind'].get(k, [0, 0])[0]}/{r['by_kind'].get(k, [0, 0])[1]}" for r in results.values()) + " |")
    return "\n".join(lines) + "\n"


def main(argv=None, env=os.environ):
    only = set(sys.argv[1:] if argv is None else argv)
    pool = {**SELF_HOSTED, **(PUBLIC if env.get("PUBLIC_ENGINES") == "1" else {})}
    engines = {name: spec for name, spec in pool.items() if not only or any(o in name for o in only)}
    text = render(run(engines, CASES["cases"]), len(CASES["cases"]))
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    main()
