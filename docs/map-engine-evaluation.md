# Map engine evaluation (CL-03)

Claude, 2026-12-21. **Docs only: nothing in the app changes, and no provider is switched.** The decision
proposal is D-007 in `docs/DECISIONS.md` (`proposed`, needs Aditya). The tile-usage *policy* side
(BUG-10) is Muse's (MU-03). This doc covers engine, cost, hosting, performance, offline and effort.
It replaces the planning part of `docs/map-engine.md` (2026-12, written before the policy audit);
that file stays as background.

## The question

Today every map (Explore `/map/`, Plan `/plan/`, navigation, the station page mini map and the walk
mini map) is **Leaflet 1.9.4 + raster PNG tiles from `tile.openstreetmap.org`**. D-003 says we keep
Leaflet unless there is a demonstrated technical reason to move. The three candidates:

| | A. Today | B. MapLibre + OpenFreeMap | C. MapLibre + self-hosted NYC PMTiles |
|---|---|---|---|
| Renderer | Leaflet 1.9.4 (BSD-2), DOM/SVG/canvas | MapLibre GL JS (BSD-3), WebGL | MapLibre GL JS + `pmtiles` (BSD-3) |
| Tiles | OSM raster PNG, 256 px | OpenFreeMap vector (OpenMapTiles schema) | Protomaps basemap extract (z0–15), one file |
| Account / key | none | none | a static host with HTTP range requests and CORS (see Hosting) |
| Cost | free | free, donation-funded | free tier somewhere, or ~$0–5/month (needs AD approval if it needs an account) |

A fourth combination was looked at and dropped: **Leaflet + `protomaps-leaflet`** (keeps all our
Leaflet code, +38 KB gzipped). It draws vector tiles on a canvas on the main thread, which is where
our pages already struggle (TBT ~1 s, below), its styles expect the Protomaps schema so it can't use
OpenFreeMap without hand-written rules, and it doesn't fix heading-up labels. It is only worth it if
C's hosting is solved *and* WebGL is ruled out.

## Why look at all: the reasons against staying on A

1. **Policy risk (BUG-10).** The OSM Foundation's tile usage policy says availability is best
   effort with no SLA, access "may be blocked without notice" if usage degrades the service,
   **offline use and prefetching are not permitted**, and apps must keep caches and attribution.
   We comply today (the service worker deliberately doesn't keep tiles), but it means a public
   launch puts every map in the app one block away from blank, and it rules out an offline street
   map for good. This is the demonstrated reason D-003 asks for.
2. **Heading-up navigation.** `nav-live.js` turns the map by CSS-rotating an oversized container.
   Raster street names turn with it and end up upside-down. A vector map rotates with
   `setBearing` and keeps labels upright, and can tilt.
3. **Dark mode.** `site.css` darkens the raster tiles with `filter: invert() hue-rotate()...`. It
   works, but colours are approximate and it costs GPU time on every pan. Vector styles have a real
   dark style.
4. **Drawing our own lines.** `map.js` computes side-by-side lanes for shared track itself
   (`latLngToLayerPoint` offsets, re-done on every zoom). MapLibre has this built in (`line-offset`),
   and draws all line shapes on the GPU instead of SVG/canvas on the main thread.

## Performance

### What we measured

Lighthouse 12.3.0, mobile, simulated slow 4G. Two runs:

| Page | Where | Perf | FCP | LCP | TBT | Bytes |
|---|---|---|---|---|---|---|
| `/map/` | CI "Browser tests", run 50860951289 (2026-12-21, local server, real OSM tiles) | 50 | 1.4 s | 8.8 s | 1,090 ms | — |
| `/plan/` | same run | 48 | 1.6 s | 8.0 s | 1,020 ms | — |
| `/map/` | this sandbox, local server, **tiles and fonts blocked**, no live feeds | 61 | 1.5 s | 4.4 s | 480 ms | 311 KB |
| `/plan/` | same | 63 | 1.5 s | 4.4 s | 510 ms | 313 KB |

For comparison, pages without the big map score 98 (Status, station page) in the CI run.

What that tells us:
- **The engine itself is not the main cost.** With no tiles at all the map pages still score ~61
  and block the main thread for ~0.5 s. The biggest main-thread items are Leaflet (777 ms boot
  on `/map/`, 152 ms of it script, the rest drawing our ~500 stations and every line shape),
  `map.js` (396 ms scripting) and `place-search.js` (282 ms). `i18n.js` (54 KB) is larger on the
  wire than Leaflet (42 KB).
- **Tiles and live data roughly double TBT and LCP** (1.1 s and 8.8 s on CI). The first view loads
  24 raster tiles (12 at z10, 12 at z11, because of the opening zoom), each a separate image
  decode.
- So: whichever engine we pick, the progressive-loading work the December audit already names
  (draw line shapes progressively, stations only in view, lazy-load the planner modules) is needed
  for a good score. Changing engine alone won't fix it.

### What we can't measure here, and the estimate

The sandbox can't reach any tile host, so B and C weren't measured. Library sizes, measured from
the npm packages:

| Library | Version checked | Raw | gzip -9 |
|---|---|---|---|
| Leaflet (vendored today) | 1.9.4 | 147 KB | 42 KB |
| MapLibre GL JS main + worker + CSS | 6.23.1 | 1,041 + 507 + 71 KB | 270 + 144 + 10 KB = **424 KB** |
| `pmtiles` (option C only) | 4.5.0 | 20 KB | 8 KB |
| `protomaps-leaflet` (dropped option) | 5.1.0 | 128 KB | 38 KB |

Estimate, to be checked by the prototype in D-007 step 2: MapLibre adds ~380 KB gzipped on map
pages and some parse time on slow phones, but moves tile decoding into a web worker and line
drawing to the GPU. On a mid-range phone that usually nets out at a similar or lower TBT once our
lines are a GeoJSON layer rather than ~500 Leaflet objects. On a slow 4G first visit it likely
costs 1–2 s more before the map is interactive unless the library is cached by the service worker
(it would be, after the first visit). **This is a judgement, not a measurement.**

Don't adopt 6.23.1 itself: it was published today. Pin a release that has been out at least two
weeks when the prototype starts.

## Cost and terms

| | A. OSM raster | B. OpenFreeMap | C. Self-hosted PMTiles |
|---|---|---|---|
| Price | free | free | free–low; depends on host |
| Limits | "heavy use" undefined; block without notice | none stated for web maps; offline downloads ≤ 3,000 tiles and ≤ 50 MB each, ≤ 4 parallel requests, user-started | ours |
| SLA | none | none ("as-is", may stop without notice) | as good as the host |
| Offline street map | **not allowed** | allowed within the limits above | allowed |
| Attribution | "© OpenStreetMap contributors", visible | "OpenFreeMap © OpenMapTiles Data from OpenStreetMap" (code MIT, data ODbL) | OpenStreetMap (ODbL produced work) + Protomaps |
| Sign-up | no | no (no key, no cookies; web apps identified by Referer) | depends on host |
| Commercial use | allowed under the policy | allowed (Muse, MU-03 review) | yes |
| Privacy | each tile request sends the rider's IP and viewport to the OSMF | each tile, glyph and sprite request sends IP and viewport to OpenFreeMap | only to our host |

OpenFreeMap's terms were last updated 2026-12-19. Muse reviewed them under MU-03 on PR #8
(2026-12-23, commit 889b807): free, no stated limits, no key or cookies, commercial use allowed, no
SLA. The tile, glyph and sprite hosts go into the privacy inventory (they see IP and viewport), as
today's OSM tile host should. **The no-WebGL Leaflet fallback keeps OSM raster tiles, so it keeps
BUG-10's exposure** for the riders who use it; a policy-safe raster source for the fallback is a
separate question. OpenFreeMap is one person's donation-funded project, so B's real risk is the same kind as
A's (it could stop), just with an explicit offline allowance and no "heavy use" clause. C removes
the third-party dependency but adds a file we must rebuild and host.

### Hosting for C

A PMTiles file is read with HTTP range requests straight from the browser, so the host must support
`Range` and send CORS headers. Estimated size for the five boroughs at z0–15: on the order of
100–250 MB (not measured: the extract needs network; a GitHub workflow can run `pmtiles extract`
against the latest Protomaps daily build and report the exact size). Protomaps discourages
hot-linking its build bucket, so we'd copy the extract to our own storage.

| Host | Range + CORS | Account needed | Notes |
|---|---|---|---|
| Our Render web service (WhiteNoise) | WhiteNoise does serve byte ranges (same origin, so no CORS needed) | no | but it adds 100–250 MB to the repo and every deploy, the file would exceed GitHub's 100 MB per-file limit unless split, and every map view wakes the sleeping free instance (BUG-06). **Not recommended.** |
| Render static site (free) | check | Render (existing) | a second Render service: needs AD (settings) |
| GitHub Releases / Pages | Releases: no usable CORS; Pages: file-size limits (100 MB per file in the repo) | no | not a fit for the full file |
| Cloudflare R2 (free tier) | yes (with the PMTiles Worker or public bucket + CORS rule) | **yes, new account** | needs AD approval (D-002) |

So C can't start without an Aditya decision on hosting, and B can.

## Offline

- **A:** street tiles can never be stored (policy). Offline users see our lines on a blank map.
- **B:** a user-started "Save the NYC map for offline" is allowed. The five boroughs need
  **973 tiles at z0–14** (computed for the box −74.26, 40.49 to −73.70, 40.92), under the
  3,000-tile limit; MapLibre overzooms z14 tiles for closer views. Whether it fits under 50 MB per
  download isn't known until measured; if not, split it by borough as the terms allow.
  The terms also ask offline-downloading apps for a **unique User-Agent**. A browser `fetch` can't
  set one, so before we promise an offline map we must confirm with OpenFreeMap that a PWA's
  user-started download, identified by its Referer, is acceptable (Muse, MU-03).
- **C:** the whole file is ours; a borough-sized extract could be cached by the service worker.

## Effort

Leaflet is used in `map.js` (2,012 lines: 11 polylines, 8 markers and 8 divIcons, 7 layer groups,
3 panes, a canvas renderer, popups, custom controls, `flyTo`/`fitBounds`), `map-layers.js` (buses,
stops, entrances, ferry), `live-trains.js` (moving train markers), `walk.js` and
`station-page.js` (mini maps) and `nav-live.js` (rotation, route arrows). Rough sizes for B:

| Step | Work | Estimate |
|---|---|---|
| Vendor MapLibre, style JSON (light + dark) close to today's look, CSP | the CSP is in `myapp/middleware.py` (Muse's security area): `img-src`/`connect-src` for the tile, glyph and sprite hosts, `worker-src blob:` | 0.5 day + Muse review |
| Lines and lanes as GeoJSON + `line-offset`, dimming, problem casings | replaces the hand-written lane maths | 1–1.5 days |
| Stations, labels, station panel, popups, controls, map styles menu | | 1 day |
| Trip drawing (route preview, walking dots, change points) | `map.js` route preview code | 1 day |
| Layers: buses, stops, entrances, ferry, live trains | `map-layers.js`, `live-trains.js` | 1 day |
| Navigation: `setBearing`/pitch instead of the CSS rotation | `nav-live.js` | 0.5–1 day |
| Mini maps (station page, walk) | small | 0.5 day |
| Tests: JS unit tests, Browser tests (Playwright + Lighthouse), iPhone checklist (AD-03) | WebGL in CI Chromium is software-rendered | 1 day |

**About 7–8 working days** for a full switch, done as several PRs. C adds the extract workflow and
hosting on top (~1 day once hosting is approved).

Risks: WebGL off or lost (old phones, some privacy browsers): keep Leaflet as the fallback. Many
open PRs touch the map and its pages (#5, #22, #24 and others), so each port step should be claimed
in HANDOFF and kept small. The e2e tests that click Leaflet DOM elements need updating.

## Recommendation (D-007, proposed)

1. **Go to B, staged, keeping Leaflet as a fallback.** It's the only option that removes the
   offline ban and the upside-down labels, needs no account or money, and can start now.
2. Prepare C as the fallback tile source, but only once Aditya picks a host (it needs either a new
   account or a second Render service).
3. Do the cheap performance work first, whichever engine: progressive line shapes, stations in view,
   lazy planner modules. That is where most of today's ~1 s TBT comes from.

Order, one PR each, nothing default until measured:
1. Muse confirms OpenFreeMap's terms (MU-03, done on PR #8 for the online case; the offline
   User-Agent question is open). The CSP change is Muse's once the hosts are fixed.
2. Prototype. **Now exists as PR #48 (IN-11, Claude Account 2)**: an isolated
   `/prototype/maplibre/` page (off in production) drawing `/api/map/` stations and lines on
   OpenFreeMap, with a benchmark workflow. Its first numbers (run 51273080392, Chromium, cold
   cache, median of 3): MapLibre loads 36–46% fewer bytes and about a quarter of the requests, but
   is ready about 1 s later (1.5–1.7 s vs 0.35–0.6 s) with about twice the heap, and draws less than
   `/map/`. PR #48 recommends not replacing Leaflet yet. That is consistent with this proposal: the
   switch is gated on step 3's "no worse" test, and today it isn't met.
3. If the prototype is no worse on slow 4G, port the rest (trip drawing, layers, navigation, mini
   maps) behind the same flag, then make it the default with Leaflet + OSM as the no-WebGL fallback.
4. Offline "Save the NYC map" within OpenFreeMap's limits, after the User-Agent question is settled.

Self-hosted PMTiles (C) is a separate decision with its own hosting choice; accepting D-007 doesn't
accept C. Merging this document doesn't start any implementation either: D-007 needs Aditya to
accept the direction first.

## Frontend / UX requirements for the MapLibre version (Gemini input, PR #8, 2026-12-23)

These are acceptance checks for the step-2 prototype and step-3 port, not extra scope for this doc:

1. **Native light and dark styles** instead of the CSS filter, using the site tokens (light
   `#F4F5F7` / `#FFFFFF`, dark `#0D0E10` / `#17191C`). Gemini offered to define the palette; the style
   JSON lives with the map code (Claude), colours from the design system (shared, claim in HANDOFF).
   Parks and water must keep readable hues in both.
2. **Upright text under rotation:** station names, line-end bullets and terminal labels stay upright
   at any bearing (`text-rotation-alignment: viewport` / HTML markers). On `main` the line-end bullets
   on `/map/` are unrotated HTML markers (`drawLineLabels` in `map.js`), so the upside-down "A"
   reported at Lefferts / Far Rockaway is most likely the heading-up CSS rotation in navigation or a
   branch build. Either way, a rotated-map check goes into the prototype's browser tests.
3. **Framing and clutter:** keep PR #24's NYC-core framing (`fitAll()` bounds without Staten Island's
   southern tip) and visible-lines train count, and PR #22's grouped layer toggles, as one layer
   popover. Shuttles (42 St, Franklin Av, Rockaway Park) get distinct bullets. Whichever of #22/#24
   merges first sets the behaviour the port must match.
4. **Offline parity:** today the service worker precaches `/api/map/`, `/api/stations/` and Leaflet,
   so offline you get our lines on a plain background. In MapLibre, "lines only" and offline are the
   same thing: a style with only a background layer plus our GeoJSON sources, no tile source. So the
   MapLibre files must be precached like Leaflet's are, and the fallback style must not request
   tiles, glyphs or sprites (bullets as HTML markers, or glyphs we host). Browser tests already have
   an offline reload check; extend it to the `?map=gl` page.

## Not covered / limits of this evaluation

- B and C weren't measured (no tile host reachable from the sandbox); performance for them is an
  estimate. The prototype in step 2 is the measurement.
- The PMTiles extract size is an estimate; a workflow run can measure it.
- No real-phone test. WebGL behaviour on Aditya's iPhone is part of AD-03 once there is a prototype.
- Policy and licence wording is Muse's to confirm (MU-03, MU-09).

## Sources

- OSM Foundation tile usage policy: https://operations.osmfoundation.org/policies/tiles/
- OpenFreeMap terms of service (updated 2026-12-19): https://openfreemap.org/tos/
- Protomaps basemap downloads and builds: https://docs.protomaps.com/basemaps/downloads
- `pmtiles` CLI (`extract`): https://docs.protomaps.com/pmtiles/cli
- Package sizes: npm packages `maplibre-gl@6.23.1`, `pmtiles@4.5.0`, `protomaps-leaflet@5.1.0`,
  `leaflet@1.9.4`, measured with `gzip -9` on 2026-12-21.
