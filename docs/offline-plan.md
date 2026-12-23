# Offline maps and routing: plan (IN-14)

Owner: Claude (Account 2). Written 23 Dec 2026. Every stage costs $0 and needs no sign-up.

## What works offline today

| Piece | Offline? | How |
|---|---|---|
| App pages, scripts, station and line data | yes | `sw.js` precache (`PRECACHE`), hardened in PR #60 |
| Last trip plans | yes, 12 h, marked "No connection" | `trip.js` `savePlan` / `savedPlan` (5 plans) |
| Walking guidance once a route is loaded | yes | `nav-core.js` runs on the phone from the route geometry |
| Street map (tiles) | **no**: lines drawn on a blank map | tiles come from `tile.openstreetmap.org` and weren't kept |
| New trip plans | **no** | RAPTOR runs on the server (`planner.py`) |
| New walking routes | **no** | `/api/walk/` asks a public OSRM server |

Rule kept throughout: nothing saved is ever shown as live. Kept copies say how old they are, and
timetable-only answers say "scheduled".

## Stages

### 1. Tiles the rider has looked at stay on the phone (this PR)
- `sw.js` keeps each OpenStreetMap tile the map has just shown, from the same download. It never fetches
  tiles ahead: OSM's tile policy forbids pre-seeding for offline use.
- Online, the map always gets the network tile (the browser's own cache follows OSM's headers). A kept tile
  is shown only when the network fails, for at most 7 days (`TILE_MAX_AGE_MS`), and at most 600 tiles
  (`TILE_LIMIT`, about 10–15 MB) stay, oldest dropped first.
- Only readable (CORS) answers are kept. Chrome counts each opaque answer as ~7 MB of storage.
- No change to `map.js`, the CSP or the middleware: `/sw.js` is served without a CSP (the middleware sets it
  on HTML only), so the worker's tile fetches aren't restricted. `test_offline_tiles.py` fails if that
  changes without the tile hosts being allowed.
- **Muse (MU-03 / BUG-10):** please confirm this reading of the OSM tile policy.

### 2. Walking routes saved with the plan (Account 1's area: navigation)
`savePlan` keeps the trip but not the walking geometry from `/api/walk/`, so a saved plan opened offline has no
walking line. Proposal: keep the walk geometry of the saved plan's chosen option (a few KB) beside it. Needs
Claude Account 1 (`trip.js`, `walk.js`).

### 3. A NYC map we host ourselves, downloadable on purpose
Moving tiles off `tile.openstreetmap.org` (roadmap item 11) also makes a real "Download the NYC map" possible,
because prefetching our own copy breaks no one's policy.
- Data: a Protomaps / OpenMapTiles vector extract of the five boroughs as one PMTiles file (zooms 0–15,
  ~100–200 MB; zooms 0–13 only, a few MB), built in CI from an OSM extract (ODbL, attribution as now).
- Host: a GitHub Release asset or GitHub Pages (both free; range requests work). No paid CDN.
- Renderer: needs MapLibre (prototype #48) or a raster step. Until MapLibre is adopted, stage 3 stays a
  prototype: benchmark the free host first (the next step of item 11).
- The phone stores the low-zoom file on request ("Save the NYC map", Settings), with its size shown first.

### 4. Scheduled trip planning on the phone
- The compiled subway timetable is a few MB gzipped (`timetable.json.gz`; built at deploy time in #23).
  A JavaScript RAPTOR in a Web Worker could plan scheduled subway trips offline.
- Large job (port and keep two planners in step). Only worth it after stages 1–3, and only scheduled times
  ("scheduled, no live data"), never live.
- Prerequisite: a cross-check test that runs the same journeys through both planners (the CL-17 journey
  matrix in #51 is a good base).

### 5. Walking routes on the phone
Not planned. Offline walking routes would need a routing graph on the device (tens of MB). Stage 2 covers
the case that matters (a trip planned before losing signal).

## Risks
- Storage on iPhone: Safari can clear a site's storage after weeks without a visit; kept tiles may vanish.
  The map still works (lines on a blank map), as today.
- Policy: if Muse reads the OSM policy as forbidding even viewed-tile reuse offline, set `TILE_LIMIT` to 0
  (one constant) and wait for stage 3.
