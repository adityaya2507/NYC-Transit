# Walking router evaluation (CL-04)

Claude, 2026-12-21. **Docs only: nothing in the app changes, and no provider is switched.** The
decision proposal is D-008 in `docs/DECISIONS.md` (`proposed`, needs Aditya). The provider *terms*
side of BUG-11 is Muse's (MU-03). This doc covers engines, cost, hosting, memory, reliability and
effort. Figures marked **estimate** have not been measured here (see "What wasn't measured").

## What we do today

`myapp/walking.py` serves `/api/walk/` from the FOSSGIS public OSRM server's foot profile
(`routing.openstreetmap.de/routed-foot`). Its published policy: **one request a second at most, a
valid User-Agent, attribution plus a "fix the map" link, no scraping, no heavy usage**. There is
no SLA. Data is refreshed about every two days. We comply: one request a second from the whole
server (a lock plus a 1.05 s gap), a 4 s queue limit, a 2,000-entry cache for 7 days keyed to
~10 m, 40 walks a minute per visitor, a 60 s pause after 3 failures, and a labelled straight-line
estimate (`"estimated": true`) whenever the router can't answer.

Who asks for walks (all through `walk.js` → `fetchWalk`):

| Caller | When | Cacheable? |
|---|---|---|
| `trip.js` / `map.js` trip cards | first and last street walk of each option shown | yes: entrance-to-address pairs repeat |
| `map.js` `walkFor` | the "just walk" comparison under `WALK_COMPARE_MAX_M` | yes |
| `nav-live.js` `loadRoute` | entering each walk stage of navigation | partly |
| `nav-live.js` reroute | every time you leave the route, **from your GPS fix** | rarely: only a start within ~10 m of an earlier one (the server keys walks at 4 decimals) |

The trip planner itself (`transit.py`, `planner.py`) never calls the router. Access, egress and
street transfers are straight line × `WALK_DETOUR` (1.25) at 4.8 km/h.

## What's wrong with that (why look at all)

1. **One request a second is the whole app's ceiling.** With the queue limit, the second and
   later visitors in the same second get estimates instead of routes. A trip page needs 2–3
   walks, so roughly one person can open a trip each 2–3 s before estimates start. Navigation
   reroutes start from wherever you are, so they rarely hit the cache, and walking navigation
   is what runs out first. That is fine
   for a beta and not for a launch.
2. **"No heavy usage" on donated servers (BUG-11).** The policy gives no number, so we can't
   say where heavy starts. Like the OSM tile servers (BUG-10, CL-03), the service can be blocked
   without notice and has no SLA. If it goes, every walk becomes an estimate with no steps and
   walking navigation stops working (it refuses estimates on purpose).
3. **Step-free trips still walk you over stairs.** CL-12 (PR #2) makes the *stations* of a
   step-free trip safe, but the street walk to and from them comes from the OSRM foot profile,
   which treats `highway=steps` as walkable and has no step-free option. A public OSRM server
   can't change its profile per request. Logged as **BUG-32**.
4. **Planned walk times and shown walk times don't agree.** The planner ranks trips on
   straight-line × 1.25, then the card shows the routed walk. Across rivers, highways, rail yards
   and parks the routed walk can be much longer than the estimate, so the "fastest" option can be
   ranked on a walk that doesn't exist. This is part of BUG-24 ("walk/arrival arithmetic must
   reconcile"). Fixing it needs many-to-many walk times (a matrix) for every candidate station,
   which a 1 request/s shared server can never supply.

Points 3 and 4 are product correctness, not just scale. They are the reasons to move even before
traffic grows.

## Candidates

| | A. Today: FOSSGIS OSRM foot | B. FOSSGIS Valhalla (public) | C. openrouteservice hosted | D. Self-hosted Valhalla | E. Self-hosted OSRM foot | F. Self-hosted GraphHopper |
|---|---|---|---|---|---|---|
| Licence (engine) | BSD-2 | MIT | GPL-3.0 / LGPL-3.0 engine, hosted API terms | MIT | BSD-2 | Apache-2.0 |
| Data | OSM (ODbL), ~2-day refresh | OSM, refresh set by FOSSGIS | OSM | OSM, we choose (weekly) | OSM, we choose | OSM, we choose |
| Account / key | none | none | **key + sign-up** (AD approval) | a server (AD approval) | a server (AD approval) | a server (AD approval) |
| Cost | $0 | $0 | $0 free tier (quota) | ~€6–9/month VPS, or $25 Render Standard | same or less | same |
| Limit | 1 req/s, "no heavy use" | same fair-use family | 2,000 directions/day, 40/min (Muse, MU-03) | our CPU | our CPU | our CPU |
| Step-free walks | no | **yes**: `pedestrian` `type: wheelchair`, `step_penalty`, `elevator_penalty` | yes: `wheelchair` profile | **yes** | no (one profile per build; a second "no steps" build doubles memory) | yes, via a custom model (`highway=steps` → avoid) |
| Matrix (many-to-many) | not allowed in practice | not allowed in practice | small, quota-counted | yes (`sources_to_targets`) | yes (`table`, very fast) | yes (matrix module is in the paid edition; open-source has none built in) |
| Turn-by-turn + street names | yes | yes, plus OSRM-compatible output (`format=osrm`) | yes | yes, `format=osrm` keeps our parser | yes (same as today) | yes (own format) |
| Change to `walking.py` | none | small | small + key in Render | small (`format=osrm`) | URL only | parser rewrite |
| Serving memory, NYC area | — | — | — | **estimate** 0.3–1 GB (tiles are memory-mapped, loaded on demand) | **estimate** under 1 GB | **estimate** 0.5–1.5 GB JVM heap |

Notes on the rows:

- **Memory.** No source gives city-sized figures. Public numbers are for the planet (OSRM foot
  ~165 GB to serve; GraphHopper 8–16 GB heap) or the USA (OSRM 8–12 GB, Valhalla 4–8 GB,
  GraphHopper 6–10 GB). A NYC-area extract cut to our `NYC_BBOX` plus a margin is a small
  fraction of the USA, so all three should fit in 1–2 GB. **That has to be measured before
  any server is bought** (below).
- **Why not on the web service.** Render Free and Starter have 512 MB, and Django already uses
  ~105 MB after the build child exits (`docs/performance-and-costs.md`). A router in the same
  container would also be rebuilt on every deploy and would add to the cold start (BUG-06). It
  needs its own service.
- **Hosting.** Hetzner's cheapest EU plans after its June 2026 price change are CX23
  (2 vCPU, 4 GB) €5.49/month and CAX11 (ARM, 4 GB) €5.99/month, plus €0.50 for IPv4, but
  those plans were reported out of stock in October 2026 and aren't sold in Hetzner's US
  locations. A US-located router isn't needed for walks (one call per walk, ~100 ms
  transatlantic is fine), but stock is a risk. Render Standard ($25/month, 2 GB) as a private
  service needs no new account, costs more and is still on a plan that Aditya pays. Either way
  it's money and an account: **D-002 applies, Aditya decides**.
- **B and C** move the dependency, they don't remove it. B is another donated FOSSGIS server
  under the same kind of fair-use policy. Using it only as a failover when A fails, or only for
  step-free walks, is low volume and fixes BUG-32 without spending anything, **if Muse confirms
  the terms allow it** (MU-03). C needs a key (AD approval) and has a hard daily quota, so a
  busy day still ends in estimates.

## Recommendation (D-008, proposed)

**D: self-hosted Valhalla on a NYC-area extract, staged.** It is the only option that fixes all
four problems: no shared-server ceiling, step-free walks per request (`type: wheelchair`),
a matrix the planner can use for walk times (BUG-24), and the OSRM-compatible output means
`walking.py` keeps its parser. OSRM (E) is faster and smaller but can't do step-free without a
second build. GraphHopper (F) can, but the open-source edition has no matrix and needs a new
parser.

Stages, each its own PR and each reversible:

1. **Now, no money:** keep A. B (FOSSGIS Valhalla) with `type: wheelchair` is for **limited
   evaluation and failover only, not a production dependency**. Muse's terms check (MU-03, PR #9
   review): fair use about 1 request/s, attribution, an `X-Client-Id` header, apps announced to
   FOSSGIS, no high traffic, and commercial use only where routing isn't a substantial part of the
   product. Routing *is* substantial here, so relying on B in production needs FOSSGIS's written OK
   first. Same fallbacks and labels as today.
2. **Measure (no money):** build a NYC-extract Valhalla in Docker on a workstation or a CI runner
   (commands below), record build time, disk, memory at rest and under load, and compare 30
   golden walks against A. Muse owns the golden-walk accuracy check (MU-11). `type: wheelchair`
   penalises steps but doesn't guarantee a step-free route (it depends on OSM tagging), so the
   BUG-32 warning stays until the golden walks show it avoids every step.
3. **Host (needs AD approval):** a small VPS or a Render private service, weekly rebuild from a
   fresh extract. `walking.py` gets a `WALK_ROUTER_URL` setting: self-hosted first, FOSSGIS OSRM
   as fallback, then the estimate. No visitor-facing change except routes that avoid stairs on
   step-free trips and fewer estimates. The router must not be an open proxy: reachable only from
   our server (private service or firewall), never from browsers. Deferred while spending stays at $0.
4. **Use it in the planner:** replace straight-line × 1.25 with matrix walk times for the
   candidate stations (cached per station entrance). This changes trip ranking, so it ships
   behind a flag with before/after trip comparisons.

If Aditya doesn't want to pay for a server, the BUG-32 warning (merged in #10) stays, stage 2 can
still be measured at no cost, and the rest of the risk is written down rather than hidden.

**Privacy (Muse):** walk requests carry GPS-derived points (navigation reroutes start at the rider's
position). Any new router, public or self-hosted, goes into the privacy inventory: what it receives,
whether it logs, and for how long.

## How to measure (stage 2)

Not run in this session: this sandbox can't reach `download.geofabrik.de` or the FOSSGIS
servers (proxy refused both), so there is no extract to build from. On any machine with Docker
and ~10 GB free disk:

```bash
mkdir valhalla && cd valhalla
curl -LO https://download.geofabrik.de/north-america/us/new-york-latest.osm.pbf
# cut to the NYC area (NYC_BBOX in myapp/geocode.py, plus ~5 km); needs osmium-tool
osmium extract -b -74.30,40.45,-73.65,40.95 new-york-latest.osm.pbf -o nyc.osm.pbf
mkdir custom_files && mv nyc.osm.pbf custom_files/
# Valhalla's scripted Docker image builds tiles from any .pbf in custom_files on first start.
# The image moved upstream (gis-ops/docker-valhalla is archived): take the current image name
# and options from valhalla/valhalla docker/README.md before running. With the archived image:
docker run -dt --name valhalla -p 8002:8002 -v "$PWD/custom_files:/custom_files" \
  -e use_tiles_ignore_pbf=False -e build_elevation=False ghcr.io/nilsnolde/docker-valhalla/valhalla:latest
# then, while it serves:
docker stats --no-stream
curl -s localhost:8002/route -d '{"locations":[{"lat":40.7614,"lon":-73.9776},{"lat":40.7600,"lon":-73.9801}],"costing":"pedestrian","costing_options":{"pedestrian":{"type":"wheelchair"}},"format":"osrm"}'
```

Record in `docs/TEST_RESULTS.md`: extract size, build time, tile disk, RSS at rest, RSS and p95
latency at 10 requests/s, and for the 30 golden walks the distance and time difference against A
and whether the wheelchair route avoided every `highway=steps` way.

## What wasn't measured

- Memory, disk and build time for a NYC extract (all **estimates** above).
- Route accuracy on NYC walks for any engine other than today's.
- openrouteservice's free tier: now confirmed by Muse (2,000 directions/day, 40/min), not by this sandbox.
- Load on today's router: there was no counter for walks served vs estimates. PR #11 (CL-04b) adds
  `walk_routed` / `walk_estimated` / `walk_busy` to `/ops/metrics/`; once deployed it gives the real
  fallback rate.

## Sources

- FOSSGIS routing server, about and usage policy: https://routing.openstreetmap.de/about.html
- Valhalla route API (pedestrian costing options, `format=osrm`): https://valhalla.github.io/valhalla/api/route/api-reference/
- OSRM planet memory (foot ~165 GB): https://lists.openstreetmap.org/pipermail/osrm-talk/2021-May/001999.html
- USA-extract figures for OSRM, Valhalla, GraphHopper: https://sumguy.com/osrm-vs-valhalla-vs-graphhopper/
- Licences (OSRM, GraphHopper) and profiles overview: https://www.pistack.xyz/posts/2026-04-25-graphhopper-vs-osrm-vs-valhalla-self-hosted-routing-engines-guide-2026/
- Valhalla Docker (archived; points to upstream `docker/README.md`): https://github.com/gis-ops/docker-valhalla
- Engine licences: https://github.com/Valhalla/valhalla (MIT), https://github.com/GIScience/openrouteservice (GPL-3.0 / LGPL-3.0)
- Hetzner 2026 prices and availability: https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/
- openstreetmap.org's own Valhalla (FOSSGIS) integration, pedestrian costing: https://git.openstreetmap.org/rails.git/blob/779811811181a2ecbeaf765e434ae11331c85786:/app/assets/javascripts/index/directions/fossgis_valhalla.js
