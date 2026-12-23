"""IN-11b: compare free raster tile hosts (no key, no sign-up) on the same NYC tiles.

    python e2e/bench_tiles.py [--rounds 2] [--out tile-bench.json]

For each host: status, bytes, time to first byte and total time per tile (cold pass, then a second pass that
should hit the CDN cache), Cache-Control, and whether CORS lets the service worker keep a readable copy (IN-14).
Runs in GitHub Actions (tile-bench.yml): the machine that edits this repo can't reach these hosts. Read-only,
about 40 tiles per host per round, sent with an identifying User-Agent as the OSM tile policy asks.
Licences and usage terms are for Muse to judge (docs/licensing.md); this only measures.
"""
import argparse
import json
import math
import statistics
import time
import urllib.request

USER_AGENT = "nyc-transit-hub tile benchmark (https://github.com/adityaya2507/NYC-Transit; one-off CI run)"
ORIGIN = "https://nyc-transit-hub-bwtw.onrender.com"
TIMEOUT_SECONDS = 20
PAUSE_SECONDS = 0.2  # politeness between requests
# Places riders look at, and the zooms the map uses most (map.js opens at 12-13, streets at 15-16).
PLACES = {"Midtown": (40.7549, -73.9840), "Downtown Brooklyn": (40.6928, -73.9903), "Jamaica": (40.7022, -73.8007),
          "Fordham": (40.8615, -73.8904), "St George": (40.6437, -74.0736)}
ZOOMS = (12, 14, 15, 16)
NEIGHBOURS = ((0, 0), (1, 0))  # the tile under each place and the one east of it
HOSTS = {
    "osm": "https://tile.openstreetmap.org/{z}/{x}/{y}.png",  # what the app uses today
    "osm-fr": "https://a.tile.openstreetmap.fr/osmfr/{z}/{x}/{y}.png",
    "carto-voyager": "https://a.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}.png",
    "carto-positron": "https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
    "osm-hot": "https://a.tile.openstreetmap.fr/hot/{z}/{x}/{y}.png",
}


def tile(lat, lon, z):
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return x, y


def tiles():
    out = []
    for lat, lon in PLACES.values():
        for z in ZOOMS:
            x, y = tile(lat, lon, z)
            out += [(z, x + dx, y + dy) for dx, dy in NEIGHBOURS]
    return out


def fetch(url):
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Origin": ORIGIN, "Referer": ORIGIN + "/map/"})
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            first = time.perf_counter()
            body = response.read()
            done = time.perf_counter()
            headers = {k.lower(): v for k, v in response.headers.items()}
            return {"status": response.status, "bytes": len(body), "ttfb_ms": (first - started) * 1000,
                    "total_ms": (done - started) * 1000, "cache_control": headers.get("cache-control", ""),
                    "cors": headers.get("access-control-allow-origin", ""), "type": headers.get("content-type", ""),
                    "cache_status": headers.get("x-cache") or headers.get("cf-cache-status") or headers.get("x-cache-status", "")}
    except Exception as error:  # noqa: BLE001 - report it, keep going
        return {"status": getattr(error, "code", None) or str(error)[:80], "bytes": 0,
                "total_ms": (time.perf_counter() - started) * 1000}


def pct(values, q):
    if not values:
        return None
    values = sorted(values)
    return round(values[min(len(values) - 1, int(q * len(values)))])


def run(rounds):
    report = {}
    sample = tiles()
    for name, template in HOSTS.items():
        passes = []
        for r in range(rounds):
            results = []
            for z, x, y in sample:
                results.append(fetch(template.format(z=z, x=x, y=y)))
                time.sleep(PAUSE_SECONDS)
            ok = [x for x in results if x["status"] == 200]
            passes.append({
                "round": r + 1, "ok": len(ok), "of": len(results),
                "errors": sorted({str(x["status"]) for x in results if x["status"] != 200}),
                "ttfb_p50_ms": pct([x["ttfb_ms"] for x in ok], 0.5), "total_p50_ms": pct([x["total_ms"] for x in ok], 0.5),
                "total_p95_ms": pct([x["total_ms"] for x in ok], 0.95),
                "kb_per_tile": round(statistics.mean([x["bytes"] for x in ok]) / 1024, 1) if ok else None,
                "cache_hits": sum(1 for x in ok if "hit" in (x.get("cache_status") or "").lower()),
            })
        first = next((x for x in results if x["status"] == 200), {})
        report[name] = {"template": template, "passes": passes, "cache_control": first.get("cache_control"),
                        "cors": first.get("cors"), "content_type": first.get("type")}
        print(name, json.dumps(report[name]), flush=True)
    return report


def table(report):
    rows = ["| Host | OK | p50 first byte (ms) | p50 / p95 total (ms), cold | p50 / p95 total (ms), 2nd pass | KB per tile | CORS | Cache-Control |",
            "|---|---|---|---|---|---|---|---|"]
    for name, r in report.items():
        cold, warm = r["passes"][0], r["passes"][-1]
        rows.append(f"| {name} | {cold['ok']}/{cold['of']} {' '.join(cold['errors'])} | {cold['ttfb_p50_ms']} | "
                    f"{cold['total_p50_ms']} / {cold['total_p95_ms']} | {warm['total_p50_ms']} / {warm['total_p95_ms']} | "
                    f"{cold['kb_per_tile']} | {r['cors'] or 'none'} | {r['cache_control'] or 'none'} |")
    return "\n".join(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--rounds", type=int, default=2)
    parser.add_argument("--out", default="tile-bench.json")
    args = parser.parse_args()
    result = run(args.rounds)
    with open(args.out, "w") as f:
        json.dump(result, f, indent=1)
    print(table(result))
