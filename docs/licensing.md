# Commercial-use and licensing inventory (December 2026, for review before a public beta)

Not legal advice: a checklist of what each piece is, its terms as we understand them, and what to
do before (or instead of) heavier or commercial use. Items marked **check** need a human to read
the current terms.

## Data

| Source | Used for | Terms (summary) | Attribution | Commercial / scale |
|---|---|---|---|---|
| MTA static GTFS (subway, supplemented, buses by borough + MTA Bus Co, LIRR) `rrgtfsfeeds.s3.amazonaws.com` | timetables, shapes, stops | MTA Developer Terms (free; may not imply MTA endorsement) **check** | "Data from the MTA" (shown in the app footer/notes) | allowed under the terms as we read them; no fee |
| MTA GTFS-realtime (subway, LIRR) `api-endpoint.mta.info` | live trains | same; no key needed since 2024 | same | same; server fetches once per 30 s per feed regardless of users |
| MTA Metro-North static GTFS `rrgtfsfeeds.s3.amazonaws.com/gtfsmnr.zip` (D-012) | Metro-North timetable, stops and lines in trip planning | same MTA Developer Terms as the LIRR feed **check** | "Data from the MTA" and "not affiliated with the MTA" in the app footer | same; compiled server-side (GitHub Actions / `myapp/mnr.py`) into `myapp/data/mnr.json.gz`, never fetched by the browser |
| MTA Metro-North GTFS-realtime `api-endpoint.mta.info/.../mnr%2Fgtfs-mnr` (D-012) | Metro-North live departures (`myapp/arrivals.py`) | same; no key | same | same; server-side only, cached 30 s per feed; not used by the live-train map |
| MTA alerts JSON | status, planned work | same | same | same |
| MTA elevator/escalator equipment list `api-endpoint.mta.info` (`nyct_ene_equipments.json`) | where each accessible street elevator is (`myapp/data/elevators.json`, built by `build_elevators` in a read-only workflow) | same as MTA GTFS-realtime (MTA Developer Terms; may not imply MTA endorsement) **check** | same ("Data from the MTA"; not affiliated with the MTA) | same; fetched only when the data file is rebuilt, never per user |
| MTA Bus Time (SIRI, GTFS-rt) | live buses (only with a key) | free key, MTA Bus Time terms, rate limits per key **check** | "MTA Bus Time" on bus popups | key needed (manual sign-up) |
| data.ny.gov: subway stations, entrances and exits | stations, entrances | NY Open Data terms (open, attribution appreciated) | data source noted in docs | allowed |
| NYC DOT Staten Island Ferry schedule | ferry times (published pattern, labelled not live) | public schedule | "NYC DOT" | fine |
| Hand-kept passages `myapp/data/passages.json` (CL-62): the MTA's 42 St Connection project page and press release (mta.info), hours and step-free status from Wikipedia's *Times Square station* article | one free passage inside the gates (42 St-Bryant Pk to the Times Sq shuttle) that the MTA's station list and transfers.txt don't have yet | facts only (an opening date, hours, a yes/no): nothing copied; the sources are listed in the file | none shown (the station names are the MTA's) | fine; re-check when `complexes.json` or `transfers.json` is rebuilt, and remove the entry once the MTA lists it |
| OpenStreetMap data (via tiles, Photon, Nominatim, OSRM, Overpass) | street map, search, walking routes, nearby places | ODbL 1.0 | "© OpenStreetMap contributors" visible on the map and navigation | allowed with attribution; share-alike only if we publish a derived database |

Every MTA feed above (subway, buses, LIRR, Metro-North; static and realtime) is fetched by our
server only. The browser never contacts `mta.info` or `rrgtfsfeeds` directly (checked by
searching `myapp/static/` and `myapp/templates/` for those hosts, 23 Dec 2026: the only hit is a
plain link to the MTA fares page).

## Services

| Service | Used for | Policy / limits | At higher traffic |
|---|---|---|---|
| OSM tile server `tile.openstreetmap.org` | raster map | Tile Usage Policy: light use, valid User-Agent/Referer, attribution, no bulk/offline download; may block heavy users | move to OpenFreeMap (free, no key) or self-hosted Protomaps PMTiles before real public traffic |
| Photon `photon.komoot.io` (server-side; from the browser only as a fallback when the server's Photon is degraded, MU-03) | search suggestions | fair use, no SLA | self-host or a paid geocoder (needs approval) |
| Nominatim `nominatim.openstreetmap.org` | full search on Enter | max 1 request/s, no autocomplete, identify the app | self-host; it's the first bottleneck at ~10k DAU |
| NYC GeoSearch (NYC Planning Labs) | addresses | public service, no stated limit | fine; cache stays |
| FOSSGIS OSRM `routing.openstreetmap.de` | walking routes | fair use (~1 request/s), shared donated servers | self-host OSRM/Valhalla (~$10–40/month) |
| Overpass API (`overpass-api.de`, hedged after 6 s to `overpass.private.coffee` and `maps.mail.ru` mirrors, from the browser) | nearby places | < 10,000 queries/day, light queries | precompute POIs nightly or self-host |
| Google Firebase Authentication | sign-in | Spark (free) plan; Google terms; free tier limits on monthly active users **check** | stays free at these scales as far as we know **check** |
| Google Fonts (Inter) | typeface | Inter: SIL Open Font License 1.1 | can self-host the font files to avoid Google requests |
| Render | hosting | Render terms; free instance sleeps, 750 hours/month | paid instance (see performance-and-costs.md) |
| Neon | Postgres | Neon terms; Free plan 100 CU-hours/project | Launch plan (pay as you go) |
| Web Push (Apple, Google, Mozilla) | alerts | their terms; payload encrypted | fine |
| GitHub Actions | tests, data builds, push cron | free minutes for the repository's plan **check** | fine |

## Libraries and assets

| Item | License | Notes |
|---|---|---|
| Django, asgiref, sqlparse | BSD-3-Clause | |
| gunicorn, whitenoise, dj-database-url, tzdata | MIT / MIT / BSD / Apache-2.0 | |
| psycopg 3 | LGPL-3.0 | used as an unmodified library: fine |
| google-auth, gtfs-realtime-bindings, protobuf | Apache-2.0 / Apache-2.0 / BSD-3 | |
| pywebpush (+ py-vapid, cryptography) | MPL-2.0 (+ MPL-2.0, Apache-2.0/BSD) | unmodified: fine |
| Leaflet 1.9.4 (vendored) | BSD-2-Clause | keep its copyright header |
| Lucide icons (vendored SVGs, lucide-static 0.468.0) | ISC (some Feather icons MIT) | LICENSE file kept in `vendor/lucide` |
| Firebase JS SDK 10.14.1 (from gstatic) | Apache-2.0 | |
| Line colours and bullets | drawn by us from MTA's published colours | not MTA logo artwork; don't use the MTA logo or "official" wording. Metro-North line names and colours come from its GTFS feed and fall under the same open MTA naming/IP question (MU-09) |
| App icons and logo | our own | |
| Test tools (linkedom, Playwright, axe-core, Lighthouse) | ISC / Apache-2.0 / MPL-2.0 / Apache-2.0 | tests only, not shipped |

## Before a public beta

1. Add an "About & data sources" line or page listing MTA, NYC DOT, OpenStreetMap (ODbL) and the
   search services, and "not affiliated with the MTA". (The footer already credits the MTA for
   subway, LIRR and Metro-North data and says the site isn't affiliated with it.)
2. Move map tiles off `tile.openstreetmap.org` before any promotion.
3. Read and record the current MTA developer terms and Firebase free-tier limits (marked **check**).
4. Have the privacy policy and terms drafts reviewed before publishing them.

## Citi Bike (added 2026-12-23, IN-09)

| Source | Licence | What we use | Obligations |
|---|---|---|---|
| Citi Bike GBFS (`gbfs.citibikenyc.com/gbfs/en/station_information.json`, `station_status.json`), published by Lyft Bikes and Scooters | Citi Bike Data License Agreement (https://ride.citibikenyc.com/data-sharing-policy): a non-exclusive, royalty-free licence to use, modify and distribute the data in a product | Dock locations, capacity, bikes / e-bikes / free docks, renting and returning flags. Fetched by our server, cached 60 s (status) and 6 h (locations) | Attribute ("Data: Citi Bike"); don't imply endorsement; don't use the CITI BIKE name or logo as our own branding (we only name the service). Data is "as is". **Muse (MU-09): please confirm the full terms.** |
| NYC Department of City Planning, Borough Boundaries (clipped to shoreline), NYC Open Data `7t3b-ywvw`, via the GeoJSON copy at github.com/dwillis/nyc-maps (`boroughs.geojson`) | NYC Open Data Terms of Use: free to use, with no restriction on reuse; "as is" | `myapp/data/land.json` (91 KB): the land masses, simplified to ~20 m by `scripts/build_land.py`, so a Citi Bike ride is never offered straight across a river (#45), and a walk to or from a stop never crosses open water (A2-19) | None required beyond the NYC Open Data terms; we credit the source here. **Muse: please confirm.** |
## NYC Ferry (added 2026-12-23, IN-06)

| NYC Ferry static GTFS (`nycferry.connexionz.net/rtt/public/resource/gtfs.zip`, linked from ferry.nyc/developer-tools) | NYC Ferry Developer Terms: "non-exclusive, non-transferable, non-assignable, revocable" rights to use the developer tools to support our product, subject to the ferry.nyc Terms and Conditions. No attribution or caching rules are stated | Routes, landings, timetable, published fares. Built in CI, bundled | Stop if revoked. **Muse (MU-09): please read the linked ferry.nyc Terms and Conditions and confirm.** |

