# IN-12 · Self-hosted Valhalla prototype (walking and cycling), 23 Dec 2026

**What:** `.github/workflows/valhalla-bench.yml` (manual, or `bench-valhalla-*` pushes; `contents: read`; $0) builds
Valhalla routing tiles for New York City on a GitHub runner. It uses BBBike's NYC OpenStreetMap extract (ODbL) and the
official `ghcr.io/valhalla/valhalla-scripted` image. It then compares 10 trips across all five boroughs with the public
OSRM foot router that `/api/walk/` uses today (routing.openstreetmap.de, FOSSGIS). Nothing in the app changes.

**Results** (run 51274085886):

| | |
|---|---|
| Extract | 154 MB `.osm.pbf` |
| Tile build + start | **48 s** |
| Tiles on disk | **249 MB** |
| Memory while serving | **113 MB**, 133 MB after the benchmark |
| Median response | **Valhalla 6 ms** walking, 5 ms cycling (local) · OSRM foot 290 ms (over the internet) |
| Walking distance vs OSRM | median difference **0.4%**; largest 8.7% (Times Sq → Grand Central, different crossing) |
| Routed | 10/10 walking, 10/10 cycling, 10/10 OSRM |

Valhalla's walking times run about 10% shorter than OSRM's for the same distance (its default walking speed is higher).
The app's own walking speed can be passed in (`walking_speed`) so times match what riders see today.

**Cycling** routes came back for all 10 trips. Most are sensible: bridges use the bike paths, and distances run 1–40%
longer than walking because of one-way streets. **One needs a look: Long Island City → Hunters Point South, 5.1 km by bike
against 1.3 km walking.** Valhalla likely avoids a park path or a street it thinks bikes can't use. Check before the
Citi Bike card (IN-09b) relies on it.

**Can it run for $0?** Probably. 249 MB of tiles and about 130 MB of RAM fit a free Docker web service (512 MB) beside
nothing else. A second free service sleeps when idle, like the app does, so `/api/walk/` would keep OSRM as the
fallback while Valhalla wakes. Creating that service is an account action for Aditya, and it adds no charge only while
it stays on a free plan.

**Recommendation:**
1. **Use it first for cycling.** Replace the straight-line estimate in `bikeplan.py` with Valhalla `bicycle` routes when
   Valhalla answers within ~1 s, and keep the labelled estimate otherwise. Fix the LIC anomaly first.
2. **Walking: keep OSRM as primary for now.** Its routes match within 0.4%, so there's no quality reason to move. The
   reasons to move are latency (6 ms vs 290 ms) and not depending on a volunteer-run public server. Revisit once the
   service has run for a week.
3. Rebuild tiles monthly in CI (48 s) from a fresh extract. The tile tar can be published as a release asset or built
   into the image.

**Licences:** Valhalla is MIT. Its routes come from OpenStreetMap data (ODbL): show "© OpenStreetMap contributors", as
`/api/walk/` already does. BBBike extracts are OSM data under the ODbL. **Muse:** please confirm.
