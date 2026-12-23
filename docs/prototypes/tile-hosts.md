# IN-11b · Free raster tile hosts for the Leaflet map (23 Dec 2026)

**Question (from #48):** can the Leaflet map move its raster tiles off `tile.openstreetmap.org` to a free host that
needs no key or sign-up, without getting slower?

**How:** `e2e/bench_tiles.py`, run by `tile-bench.yml` (read-only) on a GitHub runner, fetched the same 40 NYC tiles
(Midtown, Downtown Brooklyn, Jamaica, Fordham, St George; zooms 12, 14, 15, 16) from each host twice, with an
identifying User-Agent and the site's Origin/Referer, plus one request without them. Runs 51387186614 (bench-tiles-1)
and the run on bench-tiles-2 (same tiles, plus size range and a blank-tile check). The runner is in a US data centre,
so absolute times are lower than on a phone in NYC; the comparison between hosts is what counts.

| Host | OK | p50 first byte (ms) | p50 / p95 total (ms), 1st pass | p50 / p95, 2nd pass | KB per tile (min–max bytes) | CORS | Cache-Control |
|---|---|---|---|---|---|---|---|
| `tile.openstreetmap.org` (today) | 40/40 | 24 | 25 / 200 | 23 / 36 | 32.2 (1,466–44,719) | `*` | max-age ≈ 1 day, stale-while-revalidate 7 days |
| `tile.openstreetmap.fr/osmfr` | 40/40 | 589 | 590 / 767 | 591 / 767 | 29.6 | `*` | max-age 10 days |
| `tile.openstreetmap.fr/hot` | 40/40 | 588 | 591 / 738 | 591 / 737 | 29.3 | `*` | max-age ≈ 1 day |
| `basemaps.cartocdn.com` voyager / light_all | 40/40 | 21–22 | 21–22 / 30–31 | 21 / 24–29 | **2.0 (every tile 2,049 bytes)** | `*` | 30 days, immutable |

**Reading it:**
- **CARTO can't be judged from CI.** Every tile, at every zoom and place, with or without Origin/Referer, came back
  as the same 2,049-byte image: a placeholder, not map tiles. Whether a real browser gets real tiles, and whether
  CARTO's basemap terms allow this app's use, are open (**Muse**: licence; a Browser-tests run would show the first).
- **OSM France and Humanitarian (HOT) are about 25× slower** to first byte from the US (≈ 590 ms per tile against
  ≈ 25 ms; their servers are in France and the second pass doesn't get faster). On a phone that's a visibly slower
  map. Both run under the same kind of "light use" policy as OSM's own servers, so they don't solve the policy problem.
- **`tile.openstreetmap.org` is the fastest** of the hosts tested (Fastly CDN), sends CORS, and allows a week of
  stale use, which the offline tile cache (IN-14, #67) already relies on.

**Recommendation: don't switch raster hosts.** No free, key-less raster host tested is both fast and meant for app
traffic. The $0 ways off OSM's servers are vector tiles: OpenFreeMap (#48 measured it: fewer bytes, slower first
draw) or a self-hosted NYC PMTiles extract (IN-14 stage 5). Until then:
1. keep tile use light: the offline cache's 7-day / 600-tile limit (#67), no prefetching, and the standard OSM
   attribution;
2. the tile URL is one constant in each of `map.js`, `walk.js` and `station-page.js` (plus the CSP `img-src` in
   `middleware.py`), so a later switch is a four-line change.

**Not tested:** hosts that need a key or sign-up (Stadia, MapTiler, Thunderforest, Mapbox), which AGENTS.md rules out
without Aditya's approval.
