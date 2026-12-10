"""Search regression suite: 150+ real NYC queries through the same code the search box uses
(the server search and the browser's own Photon search, merged), in a real browser.

    python e2e/search_suite.py https://nyc-transit-hub-bwtw.onrender.com  [--out results.json]

Reports first-result and top-five accuracy (overall and per group), median and 95th-percentile
latency, and every provider problem the server reported. Queries are spaced 2.1 s apart to stay
under the site's own 30-searches-a-minute limit (about six minutes in all).
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

RUN = """async ({cases, radius}) => {
  const ps = await import('/static/myapp/place-search.js?suite=' + Date.now());
  const km = (a, lat, lon) => { const k = Math.PI / 180; return 6371 * Math.hypot((lat - a.lat) * k, (lon - a.lon) * k * Math.cos(lat * k)); };
  const norm = (s) => (s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
  const out = [];
  for (const [q, key, lat, lon, group] of cases) {
    const t0 = performance.now();
    let places = [], status = 'ok', degraded = '';
    const point = ps.parseCoordinates(q);
    if (point) places = [{ ...point, label: '' }];
    else {
      const [server, osm] = await Promise.all([ps.searchServer('/api/geocode/?q=' + encodeURIComponent(q) + '&_=' + Date.now(), 15000), ps.photonSearch(q)]);
      status = server.problem || server.status || 'ok';
      degraded = (server.degraded || []).join('+');
      const serverKnows = !!server.corrected || (server.results || []).some((p) => p.near || p.matched);
      places = ps.mergePlaces(server.results || [], osm || [], q, serverKnows);
    }
    const ms = Math.round(performance.now() - t0);
    const right = (p) => norm(`${p.name} ${p.label || ''} ${p.address || ''}`).includes(norm(key)) && (lat === null || km(p, lat, lon) <= radius);
    const at = places.slice(0, 5).findIndex(right);
    out.push({ q, group, ms, status, degraded, first: at === 0, top5: at >= 0, top: places[0] ? `${places[0].name} | ${places[0].label || ''}` : '' });
    await new Promise((r) => setTimeout(r, 2100));
  }
  return out;
}"""


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(p * len(values)))] if values else None


def main():
    base = sys.argv[1].rstrip("/")
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
    suite = json.loads((Path(__file__).with_name("search_cases.json")).read_text())
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(base + "/plan/", wait_until="load")
        page.set_default_timeout(0)
        rows = page.evaluate(RUN, {"cases": suite["cases"], "radius": suite["radius_km"]})
        browser.close()
    n = len(rows)
    first = sum(r["first"] for r in rows)
    top5 = sum(r["top5"] for r in rows)
    times = [r["ms"] for r in rows if r["group"] != "coordinates"]
    lines = [f"Search suite against {base}: {n} queries",
             f"First result right: {first}/{n} ({first / n:.0%}); in top five: {top5}/{n} ({top5 / n:.0%})",
             f"Latency: median {pct(times, .5)} ms, 95th percentile {pct(times, .95)} ms, slowest {max(times)} ms",
             f"Provider problems reported: {sum(1 for r in rows if r['status'] not in ('ok', 'no_match') or r['degraded'])}", "", "| group | queries | first | top five |", "| --- | --- | --- | --- |"]
    for group in sorted({r["group"] for r in rows}):
        g = [r for r in rows if r["group"] == group]
        lines.append(f"| {group} | {len(g)} | {sum(r['first'] for r in g)} | {sum(r['top5'] for r in g)} |")
    lines += ["", "Misses (not first):"] + [f"- {r['q']} → {r['top'] or 'nothing'}{' (in top five)' if r['top5'] else ''} [{r['status']}{' ' + r['degraded'] if r['degraded'] else ''}]" for r in rows if not r["first"]]
    print("\n".join(lines))
    if out:
        Path(out).write_text(json.dumps({"summary": lines[:4], "rows": rows}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
