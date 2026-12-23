# IN-11 · MapLibre GL + OpenFreeMap prototype (23 Dec 2026)

**What:** `/prototype/maplibre/` draws the `/api/map/` data (stations, line shapes) with MapLibre GL 4.7.1 (pinned,
Subresource Integrity) on OpenFreeMap's "liberty" vector style. It's off in production unless `PROTOTYPES=1`; DEBUG
turns it on. It has its own strict CSP: only jsdelivr scripts and OpenFreeMap tiles. Nothing else in the app changes.

**Why look at it:** the map uses raster tiles from `tile.openstreetmap.org` today. The OSM Foundation's tile usage
policy is meant for light use and discourages apps with real traffic from relying on it. OpenFreeMap is free, needs no
key and states no request limits. It serves OpenStreetMap data, so the ODbL attribution stays the same.

**Benchmark** (`map-bench.yml` run 51273080392; Chromium, cold cache, median of 3, CI runner, local server):

| Page | Viewport | Ready (ms) | Transferred (KB) | Tiles (KB) | Requests | JS heap (MB) | Console errors |
|---|---|---|---|---|---|---|---|
| Leaflet `/map/` | desktop | 608 | 1,435 | 1,011 | 83 | 9.5 | 0 |
| Leaflet `/map/` | phone | 345 | 1,412 | 802 | 75 | 10.1 | 0 |
| MapLibre prototype | desktop | 1,717 | 919 | 647 | 21 | 19.6 | 0 |
| MapLibre prototype | phone | 1,515 | 769 | 497 | 19 | 16.3 | 0 |

**Reading it:**
- MapLibre moves **36–46% fewer bytes** in **about 4× fewer requests**. That matters on phones and on metered data.
- It becomes usable **later (≈1.5–1.7 s against 0.35–0.6 s)** and uses **about twice the JS heap**. The GL library is
  ~800 KB, and its style, fonts and sprites must load before anything draws. Leaflet's "ready" fires before all its
  tiles arrive, so the gap in *visible* map is smaller than the numbers suggest, but it's still a gap.
- The prototype draws much less than `/map/`: no live statuses, labels, layers, trips or navigation. A full port would
  be bigger.

**Recommendation: don't replace Leaflet now.** Next steps, both $0:
1. **Cheapest win, low risk:** keep Leaflet and switch its raster tiles off `tile.openstreetmap.org` to a free host
   that welcomes app traffic. Measure the same way.
2. If the move to vector maps is ever wanted (offline maps, IN-14, would benefit from vector tiles and a self-hosted
   PMTiles extract), port one page at a time behind a flag, after checking older phones (WebGL) and the heap.

**Licences:** MapLibre GL JS is BSD-3-Clause. OpenFreeMap's styles and tiles carry OpenMapTiles and OpenStreetMap
attribution (shown by the map's attribution control). **Muse:** please confirm before any rider-facing use.
