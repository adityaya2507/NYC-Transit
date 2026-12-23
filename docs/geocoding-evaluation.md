# Self-hosted geocoding evaluation (CL-05)

Claude, 2026-12-22; Muse's review of 2026-12-23 folded in. **Docs only: nothing in the app changes, and no provider is switched.** This is
the shared doc AGENTS.md asks for. Claude wrote the **infrastructure** part: hosting, cost, memory,
disk, updates, speed and effort. The **accuracy** and **provider terms** sections belong to Muse
(MU-02, MU-03, MU-04) and are left open below for Muse to fill in. The decision proposal is D-010
in `docs/DECISIONS.md` (`proposed`, needs Aditya). Figures marked **estimate** were not measured
here (see "What wasn't measured").

## What we do today

| Provider | Called from | For | Limits we keep |
|---|---|---|---|
| NYC GeoSearch (NYC Planning, PAD data) | server, `geocode.py` `fetch_geosearch`; reverse in `places_api.py` | addresses while typing, reverse geocoding | `GEOSEARCH_TIMEOUT` 4 s, 24 h cache |
| Photon `photon.komoot.io` | server (`geocode.py` `fetch`, `places_api.py` reverse) **and** the browser (`place-search.js` `PHOTON_URL`) | places while typing, reverse fallback | 2-failure breaker (60 s), 24 h cache, 30 searches/min per visitor |
| Nominatim `nominatim.openstreetmap.org` | server, `geocode.py` `fetch_full`, `fetch_postal` | full search on Enter, ZIP codes | one request every `NOMINATIM_GAP_SECONDS` (1.1 s) for the whole server |
| Overpass (`overpass-api.de` + mirror) | server (`places_api.py`) and browser (`nearby.js`) | nearby places, entrances | 1.1 s gap; out of scope here |

GeoSearch is run by the city for exactly this use, has the best NYC address data we can get and
stays whatever we decide. Self-hosting only concerns **Photon and Nominatim** (both OpenStreetMap).

## Why look at all (infrastructure view)

1. **Nominatim's one request a second is the whole app's ceiling for Enter searches.** It is shared
   by every visitor, like the walking router (CL-04). `docs/licensing.md` already names it the first
   bottleneck at ~10k daily users. **Estimate:** at 10k DAU (~30k trips a day,
   `docs/performance-and-costs.md`) and one Enter search in five trips, peak hours would need more
   than one request a second, so some Enter searches would queue past the timeout.
2. **Photon and Nominatim are donated servers with no SLA** (BUG-08, BUG-09: Muse is checking our
   usage against their policies in MU-03). If either blocks us, search falls back to GeoSearch
   addresses only, and businesses disappear from results (the BUG-03 symptom).
3. **Self-hosting does not add places.** A self-hosted Photon or Nominatim serves the same
   OpenStreetMap data, so it does **not** fix businesses missing from OSM (BUG-02). That is a data
   question for Muse (MU-04), not a hosting one. Self-hosting buys capacity and independence only.

## Candidates

| | A. Today (public Photon + Nominatim) | B. Self-hosted Photon only | C. Self-hosted Nominatim only | D. Self-hosted Nominatim + Photon built from it | E. Self-hosted Pelias |
|---|---|---|---|---|---|
| Licence (engine) | GPL-3.0 (Nominatim), Apache-2.0 (Photon) | Apache-2.0 | GPL-3.0 | both | MIT |
| Data | OSM (ODbL), updated continuously | OSM; weekly prebuilt dumps from GraphHopper, or our own import | OSM, we choose (daily diffs or weekly reimport) | OSM, we choose | OSM + OpenAddresses + Who's on First + optional others |
| What it replaces | — | Photon (typing) | Nominatim (Enter, ZIP) | both | both, plus could replace GeoSearch merging |
| Stack | — | one Java 21 process, embedded OpenSearch | PostgreSQL + PostGIS + Python | PostgreSQL + PostGIS + Java | Elasticsearch + 5 Node services + libpostal |
| Minimum RAM (published) | — | none given for a region; planet "at least 64 GB" | **2 GB** or the install fails; planet 128 GB | 2 GB + Photon heap | **8 GB** ("at least 8GB RAM is required") |
| RAM, NYC area | — | **estimate** 1–2 GB (heap `-Xmx1G` plus page cache) | **estimate** 2 GB | **estimate** 3–4 GB | 8 GB (libpostal alone loads ~2 GB) |
| Disk, NYC area | — | **estimate** 1–3 GB | **estimate** 5–15 GB | **estimate** 8–18 GB | **estimate** 10–20 GB |
| Speed per query | 100–400 ms over the internet, variable | **estimate** 10–50 ms on the box | **estimate** 50–300 ms | as B and C | **estimate** 20–100 ms |
| Limit | Nominatim 1 req/s; Photon fair use | our CPU | our CPU | our CPU | our CPU |
| Cheapest host that fits | $0 | CX23 4 GB, €5.49/month | CX23 4 GB, €5.49/month | CX23 4 GB (tight) or CX33 8 GB, €8.49/month | CX33 8 GB (tight) or CX43 16 GB, €15.99/month |
| Change to our code | none | URL only (`PHOTON_URL`), response format identical | URL only (`NOMINATIM_URL`); the 1.1 s gap can go | both URLs | new parser for both providers (Muse's files) |
| Ops effort | none | low | medium (PostgreSQL to run and back up) | medium | high (6 services) |

Notes on the rows:

- **Photon for only the NYC area.** GraphHopper's prebuilt Photon dumps come for the planet and
  selected countries, and the JSON dump import filters by country (`-countries us`), not by bounding
  box. A US-wide index is far more than we need. The way to get a NYC-only Photon is to import a NYC
  extract into Nominatim, then build Photon from that database. That is option D, and it's why B on
  its own costs more disk than its size suggests if we take a country dump instead.
- **Nominatim for a small region.** The docs give planet figures only (1 TB disk, 128 GB RAM,
  ~2.5 days to import) and a hard minimum of 2 GB RAM. A New York State extract is a tiny fraction
  of the planet, so the import should take well under an hour, but this must be measured (below).
- **Updates.** Nominatim can apply OSM daily diffs, but on a small box the simplest reliable path is
  a weekly rebuild from a fresh Geofabrik extract: import into a new database, build Photon from it,
  unpack the new Photon beside the old one, swap and restart (Photon's README warns never to unpack
  over the old one). Searches keep working from the old index during the rebuild, and the public
  providers stay as the fallback if a rebuild fails.
- **Why not on the web service.** Render Free and Starter have 512 MB and Django already uses about
  105 MB after the build child exits. Nominatim's 2 GB minimum rules both out. Render Standard
  ($25/month, 2 GB) is at the minimum with nothing to spare and no persistent disk without a paid
  add-on. A geocoder needs its own machine.
- **Sharing a server with the walking router.** D-008 (CL-04) proposes self-hosted Valhalla on a
  NYC extract (**estimate** 0.3–1 GB serving). Valhalla plus option D (3–4 GB) fit together on one
  Hetzner CX33 (4 vCPU, 8 GB, €8.49/month after the June 2026 price change, plus €0.50 for
  IPv4) built from the **same** weekly Geofabrik extract. One box, one extract, one rebuild job.
  Stock and EU-only availability are risks, as written in CL-04.
- **Pelias (E)** is the most capable (address parsing, more data sources, possibly fewer missing
  businesses through extra sources), but it needs 8 GB to start, six services, and a parser rewrite
  in Muse's search code. Too heavy for this project now; worth re-checking only if Muse's accuracy
  work (MU-02, MU-04) shows that extra sources would actually find what OSM is missing.

## Recommendation (D-010, proposed)

**D: self-hosted Nominatim + Photon on a NYC-area extract, on the same server as the walking router
from D-008, staged.** It removes the one-request-a-second ceiling on Enter searches, takes both
donated servers out of the hot path, and needs only URL changes because the response formats stay
the same. It does **not** add missing businesses (BUG-02).

Stages, each its own PR and each reversible:

1. **Now, no money:** keep A. Muse finishes the policy fixes (MU-03: duplicate Photon requests, no
   Nominatim autocomplete).
2. **Measure (no money):** build Nominatim from a NYC extract and Photon from it in Docker on a
   workstation or a CI runner (commands below). Record import time, disk, memory at rest and under
   load, and p95 latency. Muse runs `e2e/search_suite.py` against it next to production, to show
   results don't get worse (that's Muse's accuracy call, not mine).
3. **Host (needs AD approval under D-002; conditions in "Stage 3 conditions" below):** one Hetzner CX33 (or a Render private service if
   Aditya prefers no new account) shared with Valhalla, weekly rebuild. `geocode.py` gets
   `PHOTON_URL` and `NOMINATIM_URL` from settings: self-hosted first, public servers as fallback.
   **That code change is in Muse's file**, so Muse makes it or agrees to it in HANDOFF first. No
   visitor-facing change except fewer "No places found" when a public server struggles.

If Aditya doesn't want a server, A stays and the ceiling is written down here rather than hidden.

## How to measure (stage 2)

Not run in this session: this sandbox can't reach `download.geofabrik.de` (the proxy refused it in
CL-04 as well). On any machine with Docker and ~25 GB free disk:

```bash
mkdir geocoder && cd geocoder
curl -LO https://download.geofabrik.de/north-america/us/new-york-latest.osm.pbf
# Optional: cut to the NYC area (NYC_BBOX in myapp/geocode.py, plus ~5 km); needs osmium-tool.
# Keep the margin: a search for "Newark Airport" or "Yonkers" should still find something.
osmium extract -b -74.30,40.45,-73.65,40.95 new-york-latest.osm.pbf -o nyc.osm.pbf
# Nominatim in Docker: take the current image and options from the mediagis/nominatim-docker
# README before running (the current Nominatim release is 5.3; use the matching image tag):
docker run -d --name nominatim -p 8080:8080 -e PBF_PATH=/data/nyc.osm.pbf \
  -e IMPORT_STYLE=full -v "$PWD:/data" mediagis/nominatim:<tag from the README>
docker logs -f nominatim        # note the import time from the log
docker stats --no-stream        # RSS at rest
curl -s 'localhost:8080/search?q=Barclays+Center&format=jsonv2&limit=3'
# Photon from that database: see komoot/photon docs/usage.md for -nominatim-import options
# (host, port, password, languages). Then compare:
curl -s 'localhost:2322/api?q=Lucky+Strike&limit=5'
```

Record in `docs/TEST_RESULTS.md`: extract size, Nominatim import time and database size, Photon
index size, RSS for each at rest, p95 latency at 10 requests a second, and the rebuild time for the
weekly job. Muse records the search-suite comparison.

## Accuracy (Muse, MU-02 / MU-04)

From Muse's review of PR #14 (2026-12-23); Muse owns the measurements:

- **Edges of the box.** The extract bounding box already includes Newark and reaches Yonkers.
  Edge-effect checks (places just inside and outside it) go into the MU-02 search suite.
- **Ranking.** A self-built Photon may rank results differently from photon.komoot.io, so stage 2
  must compare the search suite on both before anything switches.
- **Pelias sources** each need a licence check before use, and no source should be added just to
  "fix" BUG-02 automatically.

## Provider terms (Muse, MU-03)

From Muse's review of PR #14 (2026-12-23); the checks are MU-03 / MU-09:

- Licences to record before stage 3: OSM data (ODbL, attribution as in `docs/licensing.md`),
  Geofabrik extract terms, GraphHopper's Photon dump terms, the engines (Nominatim GPL-3.0,
  Photon Apache-2.0), and each Pelias source if Pelias is ever used.
- The browser's direct calls to `photon.komoot.io` (`place-search.js`) must be removed or proxied
  through our server.
- Any fallback to the public servers must be bounded, logged and within their terms.

## Stage 3 conditions (from Muse's review)

Self-hosting makes us responsible for operating a geocoder. Before stage 3:

- It is **never an open, unauthenticated public endpoint**: only our web service can query it
  (private network or a shared secret held in Render's environment), with TLS and a rate limit.
- Patching the OS, PostgreSQL, Java and the engines is part of the weekly rebuild job.
- The `geocode.py` change is Muse's (or agreed with Muse in HANDOFF).

## What wasn't measured

- Memory, disk, import time and latency for a NYC-area Nominatim and Photon (all **estimates**
  above). Published figures are for the planet only, plus Nominatim's 2 GB minimum and Pelias's 8 GB.
- Our current query volume per provider. `/ops/metrics/` counts trips and navigation but not
  searches. The 10k-DAU ceiling above is an estimate from the trip figures.
- Whether a Hetzner CX33 is in stock today, and Render private-service pricing for 4–8 GB.

## Sources

- Nominatim installation (requirements, release 5.3.3): https://nominatim.org/release-docs/latest/admin/Installation/
- Nominatim licence (GPL-3.0): https://git.openstreetmap.org/nominatim.git/blob/HEAD:/COPYING
- Photon README (Java 21, embedded OpenSearch, dumps, updates): https://github.com/komoot/photon
- Photon exports renewed, JSON dumps and `-countries` filter (2025-08-13): https://nominatim.org/2025/08/13/photon-exports-renewed.html
- Pelias Docker (8 GB minimum, services): https://github.com/pelias/docker
- Hetzner price adjustment (from 15 June 2026): https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/
- Walking router evaluation and D-008: `docs/walking-router-evaluation.md` (PR #9)
