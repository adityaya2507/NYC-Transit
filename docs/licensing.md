# Commercial-use and licensing inventory (December 2026, for review before a public beta)

MU-09 register update, 2026-12-25 (Muse, against `main@ac6032b`): provider pages below were
read on 2026-12-25 where a URL + date is given. Status words: **verified** = terms read and
our current use fits them; **check** = exact question recorded, owner/provider answer needed;
**blocked** = current use must change before promotion/commercial use. This file is the
register; it is not legal advice.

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
| OpenStreetMap data (via tiles, Photon, Nominatim, OSRM, Overpass) | street map, search, walking routes, nearby places | ODbL 1.0 | "© OpenStreetMap contributors" visible on the map and navigation | allowed with attribution; share-alike only if we publish a derived database |

Every MTA feed above (subway, buses, LIRR, Metro-North; static and realtime) is fetched by our
server only. The browser never contacts `mta.info` or `rrgtfsfeeds` directly (checked by
searching `myapp/static/` and `myapp/templates/` for those hosts, 23 Dec 2026: the only hit is a
plain link to the MTA fares page).

**MTA data feed terms — read 2026-12-25** (https://www.mta.info/developers/terms-and-conditions
and https://www.mta.info/developers): feeds are provided without charge; we must host the data
on a non-MTA server and never make it available directly from MTA servers (we comply:
server-side fetch + bundled/compiled data only); we must not state/imply the app is licensed by
the MTA or that data is accurate/complete/timely (footer says "not affiliated"; terms draft
says times can be wrong); **if real-time data shown lags the feed by more than 1 minute we must
say it may not be real time** — **check**: verify every live surface either stays under 1 minute
or carries that wording (30 s feed cache + client refresh makes this plausible but unproven);
we must not modify/delete data (we may use a subset) — **check**: our derived/compiled
timetables and typical-times estimates must stay labelled as ours, not presented as MTA data.
Logos/maps/symbols need a separate MTA licence: free for an approved free app, commercial/
ad-sponsored apps may be charged. We use no MTA logo; line bullets/colours are drawn by us.
**check (owner)**: does "NYC Transit Hub" + MTA line names/colours (incl. Metro-North) need an
MTA IP licence application before a public/commercial beta, and is the app name clear of MTA
marks? No clearance note exists yet.

## Services

| Service | Used for | Policy / limits | At higher traffic |
|---|---|---|---|
| OSM tile server `tile.openstreetmap.org` (`map.js`, `station-page.js`, `walk.js`) | raster map | **blocked for promotion** (BUG-10/CL-03). Tile Usage Policy read 2026-12-25 (https://operations.osmfoundation.org/policies/tiles/): visible attribution, valid Referer, cache per headers/≥7 days, no bulk/offline, heavy use may be blocked without notice; commercial services warned access may be withdrawn | move to OpenFreeMap (free, no key) or self-hosted Protomaps PMTiles before real public traffic |
| Photon `photon.komoot.io` (browser **and** server; duplicate calls are BUG-08) | search suggestions, reverse fallback | fair use, no SLA, no published commercial terms; extensive use throttled/banned (komoot Photon README as summarised in search results read 2026-12-25 — **check**: re-read the README itself before beta and record the quote) | self-host or a paid geocoder (needs approval) |
| Nominatim `nominatim.openstreetmap.org` | full search on Enter | **verified** 2026-12-25 (https://operations.osmfoundation.org/policies/nominatim/): absolute max 1 request/s **per application** (all users summed), no autocomplete, identifying User-Agent/Referer, attribution, cache results. Our server spaces calls 1.1 s (`geocode.py`) but the lock is per-process, so >1 worker can exceed 1/s in aggregate — **check** at scale | self-host; it's the first bottleneck at ~10k DAU |
| NYC GeoSearch (NYC Planning Labs) | addresses | public service, no stated limit | fine; cache stays |
| FOSSGIS OSRM `routing.openstreetmap.de` | walking routes | fair use (~1 request/s), shared donated servers | self-host OSRM/Valhalla (~$10–40/month) |
| Overpass API `overpass-api.de` (server `/api/nearby/` and browser) | nearby places | < 10,000 queries/day and < 1 GB/day is the published safe-harbour (OSM wiki, read 2026-12-25) | precompute POIs nightly or self-host |
| Overpass mirror `overpass.private.coffee` (browser-direct, `nearby.js`) | nearby places fallback | "Feel free to use our service in any project, there is no rate limit in place. Please notify us in advance if you intend to use our service in a large scale project" (OSM wiki instance table, read 2026-12-25: https://wiki.openstreetmap.org/w/index.php?title=Overpass_API&diff=2974134&oldid=659635) — **check**: notify before beta-scale use; no privacy terms found | notify operator or drop the mirror |
| Overpass mirror `maps.mail.ru` / VK Maps, Russia (browser-direct, `nearby.js`) | nearby places fallback | **blocked**: the OSM wiki instance table marks this instance "temporarily suspended from March 16, 2026" (read 2026-12-25, URL above); sending riders' IPs + rounded points to a suspended third-country mirror is undisclosed in the privacy draft and buys nothing | remove from `nearby.js` and the CSP `connect-src` (MU-03) |
| Google Firebase Authentication | sign-in | **check**: which plan is the project actually on (Spark vs Blaze, Identity Platform upgrade or not)? Only Aditya's console can answer. Published shape (secondary summaries read 2026-12-25, confirm on firebase.google.com/pricing): plain Firebase Auth social sign-in has no MAU charge; the 50,000-MAU free tier + per-MAU pricing applies to the Identity Platform upgrade, which on Spark caps at 3,000 daily active users. We use Google sign-in only, no phone/SMS | confirm plan in console; no spend authorised |
| Google Fonts (Inter) | typeface | Inter: SIL Open Font License 1.1 | can self-host the font files to avoid Google requests |
| Render | hosting | Render terms; free instance sleeps, 750 hours/month | paid instance (see performance-and-costs.md) |
| Neon | Postgres | Neon terms; Free plan 100 CU-hours/project | Launch plan (pay as you go) |
| Web Push (Apple, Google, Mozilla) | alerts | their terms; payload encrypted | fine |
| GitHub Actions | tests, data builds, push cron | **check**: repository plan / included minutes and current usage are account facts only Aditya can see; public-repo standard runners are normally free, private-repo minutes are metered — confirm which applies before beta traffic adds runs | fine once confirmed |
| GitHub Actions third-party actions | CI/deploy | `actions/checkout@v4`, `setup-node@v4`, `setup-python@v5`, `upload-artifact@v4` (GitHub, MIT) and `einaregilsson/beanstalk-deploy@v22` (third-party, deploy workflow) — **check**: pin/verify the third-party action and confirm it is still wanted, since deploy no longer targets that platform on the evidence in `render.yaml` | remove or pin by SHA |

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
5. **No repo `LICENSE`/`NOTICE`** (vendored Leaflet/Lucide keep theirs). **check (owner)**:
   proprietary vs open-source before beta; if open, write the ODbL share-alike analysis for
   bundled derived data (`myapp/data/*`, see `myapp/data/README.md`) first.
6. `nyctransit.zip` is committed at the repo root — **check**: remove it or document why it
   exists (stale-artefact / provenance risk). Not removed by MU-09 (owner call, no deletions).
7. "Student project" User-Agent strings (`geocode.py`, `walking.py`, `bustime.py`,
   `build_bus_data.py`) contradict commercial positioning and Nominatim/OSRM identification
   expectations — replace with app name + contact URL (MU-03).
8. Attribution present: footer MTA + not-affiliated + OSM + data.ny.gov; map/walk/nearby OSM
   credits. Missing/weak: search-dropdown attribution (server sends a `source` string the UI
   does not show), NYC Ferry credit, NYC DOT credit visibility beyond ferry legs, GeoSearch
   credit in UI, About/data-sources page (item 1).

## NYC Ferry (added 2026-12-23, IN-06)

| Source | Licence | What we use | Obligations |
|---|---|---|---|
| NYC Ferry static GTFS (`nycferry.connexionz.net/rtt/public/resource/gtfs.zip`, linked from ferry.nyc/developer-tools) | NYC Ferry Developer Terms: "non-exclusive, non-transferable, non-assignable, revocable" rights to use the developer tools to support our product, subject to the ferry.nyc Terms and Conditions. No attribution or caching rules are stated | Routes, landings, timetable, published fares. Built in CI, bundled | Stop if revoked. MU-09 read the linked Terms 2026-12-25 (https://www.ferry.nyc/legal-2/): site content is NYC Ferry/NYCEDC property, copying/redistribution prohibited **except as expressly permitted under the Developer Terms**; site use licence is personal-use only; NYC Ferry trademark/service mark and NYCEDC logos may not be reproduced without written consent. So the Developer Terms grant (revocable, non-transferable) is the only basis for bundling `myapp/data/nycferry.json.gz` — **check (owner)**: is a free public-beta (and later commercial) app within "test, design, and support your products and services", is any attribution required in practice, and what is the removal plan (drop bundled file + routes) if revoked? No NYC Ferry/NYCEDC logo is used; the name appears as factual route labelling — keep it that way. |

