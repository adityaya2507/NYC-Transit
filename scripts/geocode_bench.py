"""IN-13 / D-010 stage 2: self-hosted geocoders on a NYC extract against the public servers the app uses.

Run by .github/workflows/geocode-bench.yml after it imports New York City into Nominatim (and builds
Photon from it). For every case in e2e/search_cases.json: is the top result within the case's radius
of the expected point, and how long did it take. Public servers are asked politely (Nominatim: one
request a second, with a User-Agent, as its usage policy requires). Measures only.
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
UA = {"User-Agent": "nyc-transit-class-project (geocoder benchmark, CI)"}
VIEWBOX = "-74.26,40.92,-73.68,40.49"  # NYC, as the app asks
ENGINES = {
    "nominatim (self-hosted)": ("nominatim", os.environ.get("NOMINATIM_LOCAL", "http://127.0.0.1:8080"), 0.0),
    "photon (self-hosted)": ("photon", os.environ.get("PHOTON_LOCAL", "http://127.0.0.1:2322"), 0.0),
    "nominatim (public)": ("nominatim", "https://nominatim.openstreetmap.org", 1.1),
    "photon (public)": ("photon", "https://photon.komoot.io", 0.25),
}


def km(a, b):
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(h))


def ask(kind, base, query):
    if kind == "nominatim":
        url = f"{base}/search?" + urllib.parse.urlencode({"q": query, "format": "jsonv2", "limit": 1, "viewbox": VIEWBOX, "bounded": 1})
    else:
        url = f"{base}/api/?" + urllib.parse.urlencode({"q": query, "limit": 1, "lat": 40.73, "lon": -73.94, "bbox": VIEWBOX})
    started = time.perf_counter()
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20) as response:
        data = json.loads(response.read())
    ms = (time.perf_counter() - started) * 1000
    if kind == "nominatim":
        return ((float(data[0]["lat"]), float(data[0]["lon"])) if data else None), ms
    feats = data.get("features") or []
    return ((feats[0]["geometry"]["coordinates"][1], feats[0]["geometry"]["coordinates"][0]) if feats else None), ms


def percentile(values, share):
    """Nearest-rank percentile (share in 0-1) of a non-empty list."""
    ordered = sorted(values)
    return ordered[max(0, math.ceil(share * len(ordered)) - 1)]


def run(engines, cases, ask=ask, sleep=time.sleep):
    """{engine: {"hits", "n", "errors", "p50", "p95", "by_kind"}} for the given cases."""
    results = {}
    for name, (kind, base, gap) in engines.items():
        hits, by_kind, times, errors = 0, collections.defaultdict(lambda: [0, 0]), [], 0
        for query, _prefix, lat, lon, category in cases:
            try:
                point, ms = ask(kind, base, query)
                times.append(ms)
                ok = point is not None and km(point, (lat, lon)) <= RADIUS_KM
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
    lines = [f"### Geocoders on {n} NYC search cases (top result within {RADIUS_KM} km)", "",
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


def main(argv=None):
    only = set(sys.argv[1:] if argv is None else argv)
    engines = {name: spec for name, spec in ENGINES.items() if not only or any(o in name for o in only)}
    text = render(run(engines, CASES["cases"]), len(CASES["cases"]))
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    main()
