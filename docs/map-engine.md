# Map engine: Leaflet today, MapLibre GL investigated

## Why look at MapLibre
The map is Leaflet with OpenStreetMap's raster tiles. Raster tiles are pictures, so when navigation
turns the map with you ("Turns with me"), street names turn too, and there's no tilt (pitch) or
smooth camera rotation. A phone maps app draws vector tiles on the GPU instead, which keeps labels
upright and allows bearing, pitch and smooth fly-to camera moves.

## What would work for free
| Piece | Option | Cost / limits |
|---|---|---|
| Renderer | **MapLibre GL JS** (BSD, the open fork of Mapbox GL 1.x) | Free. ~800 KB of JS (vs ~40 KB Leaflet); needs WebGL (all current iPhones/Androids have it) |
| Vector tiles | **OpenFreeMap** (`tiles.openfreemap.org`, OpenMapTiles schema) | Free, no key, no stated request limit; donation-funded, no SLA |
| Fallback tiles | Self-hosted **Protomaps** PMTiles file for NYC (~100–200 MB) on any static host/CDN | Free tier of Cloudflare R2 or GitHub Releases + a range-request host; zero per-request cost |
| Styles | OpenFreeMap "liberty"/"positron" styles, or a custom style JSON | Free |

All of these meet the "no paid services, no sign-ups" rule. MapLibre gives `map.setBearing`,
`setPitch`, `easeTo({center, bearing, zoom, pitch})` with labels kept upright: exactly what
heading-up navigation needs.

## Risks / costs
- **Size and speed:** +~800 KB JS; first load on a slow phone is noticeably slower. Load it only for navigation.
- **CSP:** add `tiles.openfreemap.org` (and the style/glyph/sprite hosts) to `img-src`/`connect-src`,
  and `worker-src blob:` (MapLibre uses web workers).
- **Rewrite:** `map.js` (~1,500 lines) is Leaflet-specific (layers, markers, canvas lines). A full
  swap is a multi-day job; the subway schematic and station layers would need rebuilding as
  GeoJSON sources + style layers.
- **Testing:** it can't be checked in this project's sandbox (no network for tiles), only in CI
  browsers and on the live site.

## Recommended plan (not started yet)
1. Vendor `maplibre-gl.js`/`.css` into `static/myapp/vendor/maplibre/` via a GitHub workflow
   (npm is blocked where this repo is edited), behind a feature flag (`?map=gl`).
2. Use MapLibre **only for the full-screen navigation view** first: the planner keeps Leaflet. The
   navigation view needs just: the walking route, ride lines, the blue dot, entrance/exit pins and
   the camera (bearing = smoothed heading, pitch 45°, zoom from `cameraZoom`).
3. Test in CI browsers (Chromium/WebKit) and then on an iPhone with the checklist; keep Leaflet as the
   fallback when WebGL isn't available.
4. If it's good, move the planner map over in a second step.

Leaflet stays the working map until a replacement has passed those tests.
