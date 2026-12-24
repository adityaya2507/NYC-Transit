# Architecture

How NYC Transit Hub is put together, and why.

## Overview

```
Browser (vanilla ES modules, Leaflet)            Django app on Render (gunicorn + whitenoise)
──────────────────────────────────────           ───────────────────────────────────────────────
home.js / profile.js / places.js     ──HTTP──▶   /api/trip      transit.py ─▶ planner.py ─▶ router.py (RAPTOR)
map.js / trip.js / station-page.js                              (falls back to transit.py typical times)
journey.js / live-trains.js                      /api/trains    trains.py    (estimated train positions)
dashboard.js / stops.js / reliability-card.js    /api/health    views.py     (public readiness; detail at /api/health/diagnostics/, staff/token)
                                                 /api/reliability reliability.py (status history ─▶ Postgres)
                                                 /api/csp-report  middleware.py  (security-policy reports)
                                                 /api/line      transit.py
sw.js (offline cache, push)                      /api/exits     transit.py
                                                 /api/arrivals  arrivals.py  ──▶ MTA GTFS-realtime (protobuf)
                                                 timetable.py (background) ──▶ MTA static GTFS (supplemented)
                                                 /api/status    mta.py       ──▶ MTA alerts JSON ─▶ Postgres (Neon)
                                                 /api/geocode   geocode.py   ──▶ Photon (OpenStreetMap)
                                                 /api/push/*    push.py      ──▶ Web Push (VAPID)
Static data, built offline and committed:
  data/stations.json  (MTA station list)   data/transit.json (GTFS shapes, stop order, times)
  data/exits.json     (MTA entrances)
```

There is no build step for the frontend; each page loads a few small ES modules. The
backend is a single Django app with plain JSON endpoints.

## Pages

| URL | Template / script | Job |
| --- | --- | --- |
| `/` | `home.html`, `home.js` | The hub: "Where to?" search from your location, shortcuts, live network meter, disruptions, stations near you with live departures, your commute and saved stations, recent trips, a visitor guide. |
| `/plan/` | `map.html` (plan mode), `map.js` | Journey planner: saved places and recent trips one tap away, options, steps, journey mode. |
| `/map/` | `map.html` (explore mode), `map.js` | Explore: every line, live trains, stations, step-free highlights; directions one tap away. |
| `/lines/` | `dashboard.html`, `dashboard.js`, `reliability-card.js` | Service status: headline, problems, every line by trunk, line details, reliability history. |
| `/stops/` | `stops.html`, `stops.js` | Every stop a line makes (a tab of Status). |
| `/stations/`, `/station/<id>/` | `dashboard.html`, `station.html` | Find a station; a station's departure board, elevators, alerts, exits, neighbours. |
| `/profile/` | `profile.html`, `profile.js` | Saved places, commute, your lines, saved stations, trip history, alerts and preferences, clear-my-data. |

`/plan/` and `/map/` are one template and one script in two modes (`body[data-page]`), so
the planner and the explorer can't drift apart.

## Data pipeline

| File | Built by | From |
| --- | --- | --- |
| `data/stations.json` | `import_stations` | data.ny.gov MTA Subway Stations (39hk-dx4f) |
| `data/transit.json` | `build_transit_data --gtfs-dir … [--lirr-dir …]` | MTA static GTFS (`gtfs_subway.zip`, `gtfslirr.zip`) |
| `data/exits.json` | `build_exits --entrances … --corners …` | MTA Subway Entrances and Exits (i9wp-a4ja), plus the older release that names street corners |
| timetable (`$TIMETABLE_PATH`, default a temp file) | `timetable.compile_gtfs`, at start-up | MTA `gtfs_supplemented.zip` (next week's planned work included), else `gtfs_subway.zip` |

`build_transit_data` keeps one stop pattern per pair of end stations (the trip closest to
midday, so night-time routings don't leak in), drops stops a line doesn't make by day,
stores everything in the northbound ("N") order, and simplifies each track shape with
Douglas–Peucker (8 m tolerance) while **always keeping the point nearest each station**,
so a trip can be cut out of the shape exactly between two stops.

## Routing

Trip planning has two engines with the same response shape, so the pages don't care
which one answered:

1. **Timetable routing** (`timetable.py`, `router.py`, `planner.py`), used whenever the
   timetable is loaded. Responses carry `"basis": "timetable"` and `"timed": true`.
2. **Typical travel times** (`transit.py`, below), used while the timetable is still
   loading, if the timed planner raises, finds nothing, or for LIRR trips.

### The timetable (`myapp/timetable.py`)

Every scheduled subway train, compressed into **patterns**: trains that make the same
stops with the same gaps (rounded to 30 s) share one pattern holding its stops, its
offsets from the first stop, and the start times of its trains for each service
(weekday, Saturday, Sunday, holidays…). About 7,000 patterns cover the whole subway and fit in a
few MB of memory.

`ensure_loaded()` runs at start-up. It reads the cached copy (`TIMETABLE_PATH`, or the
bundled `data/timetable.json.gz` if present) and, if that's missing or more than 2 days
old, downloads and compiles the MTA's static GTFS in a background thread. A file lock
stops two gunicorn workers compiling at once. `/api/health/` reports
`{"ok", "version", "timetable": {"ready", "loading"}, "buses": {…}, "database": {"ok"}}` so a deploy can be checked; full detail (feed ages, patterns, provider) is at `/api/health/diagnostics/` for staff/token callers.

### RAPTOR (`myapp/router.py`)

Round-based public transit routing: round *k* finds the earliest arrival everywhere
using *k* trains. Each round scans every pattern that stops somewhere improved in the
previous round, boards the earliest train you can actually catch there, and rides it
along. The result is the earliest arrival for each number of changes, which is exactly
the "fastest" vs "fewest transfers" trade-off.

- Up to 5 rounds (four changes); 120 s to change trains within a station.
- Walking between stations uses the same transfer links as below; leaving the system
  mid-trip costs a 600 s penalty (you pay again).
- Waits are real: a train that left before you reached the platform is gone, night and
  weekend patterns apply, and lines that aren't running aren't used.

### Live trains in routing (`myapp/planner.py`)

`plan_timed` builds the routes for the service day, then merges the live GTFS-realtime
trips: for each line and direction, scheduled trains that started before the newest live
trip are dropped and the live predictions take their place, so delays and cancellations
count. Live data is used for trips starting within 90 minutes; a feed older than 5
minutes is ignored. The response says how many feeds were used (`live_feeds`) and
missing (`live_missing`), and each ride says whether its times are live or scheduled.

- **Arrive by** is a binary search over departure times (3 hours down to ~20 s).
- **Choosing options:** an option with more changes is dropped if one with fewer changes
  arrives no more than 2 minutes later per change saved. Options arriving much later than
  the best (more than half the trip's length, at least 8 and at most 15 minutes) are dropped.
  Least walking only considers stations within 3 minutes of the closest one.
- Step-free, avoided lines and disrupted lines are applied as in the typical-times engine.

### Step-free trips

Both engines only board, change or get off at stations listed as ADA accessible whose
accessible elevator isn't reported out of service right now (`planner._blocked_stations`).
A station you pick that has several platforms (14 St-Union Sq is three station ids, only
two with elevators) is narrowed to its accessible platforms (`transit.step_free_ends`), so
a step-free trip can't start or end on a platform without an elevator. If none of a
station's platforms is accessible, the trip still runs and carries a warning.

### How routes are checked

`test_phase2.RouteRealismSweep` plans 40 seeded random trips at rush hour, on a Saturday
afternoon and at 2:30 a.m. on the bundled 2017 timetable, and step-free trips between random
accessible stations. Every option must: have rides that take time and stop at least twice,
never board before the previous train arrives (plus change time at the same station), walk
between stations when changing between them, never travel faster than 90 km/h between two
stops, and, when step-free, only use accessible stations. This sweep found the Union Sq
platform bug above.

### Typical travel times (`myapp/transit.py`)

**Graph.** States are `("at", station, fresh)` on foot and `("ride", station, line, direction)`
on a train. Edges:

- ride hop to the next stop (scheduled minutes from GTFS),
- alight (0 min), board (0 min for the first train, `TRANSFER_MIN` = 4 min after that),
- walk between stations: inside one complex (free), or up to 600 m on the street,
- from the start point to nearby stations and from stations to the end point (walking time
  at 4.8 km/h with a 1.25 detour factor).

Keeping the direction in the state stops a path from "riding" up one branch and down
another without changing trains, and lets a transfer know whether it's the same platform
(same direction) or the other one.

**Search.** Dijkstra with a binary heap (`heapq`). The graph has about 2,400 states (1,861
station-line-direction states plus the on-foot ones) and 1,200 walking links; one search
takes ~3 ms and a full plan with every strategy ~20 ms. The cost of an edge is its minutes adjusted by a `Weights` object:

| Strategy | Weights |
| --- | --- |
| Fastest | real minutes + 5 min per change of train |
| Fewest transfers | + 30 min per change |
| Least walking | walking minutes ×4 |
| Avoids disruptions | +15 min to board a line with delays or service changes (live alerts) |
| Alternatives | the fastest trip's first line, then its last line, made unavailable |

Every strategy runs, duplicates are merged ("2 then 1" and "3 then 1" are one option when
the 2 and 3 make the same ride), options far slower than the fastest are dropped, and each
remaining option is labelled with what it's best at. Suspended lines are never used if
any other way exists. Leaving the system mid-trip adds a 10 min penalty (you pay again).

**Step-free trips** only allow getting off or changing at stations listed as ADA accessible,
and the exits shown are elevators.

This engine uses typical travel times rather than a timetable, so on its own it doesn't
know that a line isn't running at 3 a.m. or that a train leaves every 12 minutes. That's
why it's only the fallback now; the trip page says it's showing typical times when it answered.

## Live data

- **Arrivals** (`arrivals.py`): the eight subway GTFS-realtime feeds (plus LIRR) are fetched
  in parallel, parsed with `gtfs-realtime-bindings`, indexed by stop, and cached for 30 s
  in memory. Every response carries `updated` (when the feed was read) and `available`.
  The same feed cache serves arrivals, the timed planner and train positions, so one MTA
  request per feed per 30 s covers all three.
- **Train positions** (`trains.py`, `/api/trains/`): the subway feeds have no GPS, only each
  train's next stop and predicted times. A train is placed on the real track shape
  between its last stop and its next one, by how much of that hop's time has passed.
  Every position is marked `"estimated": true`; trains on a feed older than 3 minutes are
  marked `stale`, and after 10 minutes they're dropped. LIRR is not included.
- **Alerts and status** (`mta.py`): the MTA alerts JSON is synced into Postgres at most
  once a minute when someone asks for it; `route_statuses()` turns active alerts into one
  status per line. The trip planner uses these statuses to label and avoid disrupted lines.
- **Push** (`push.py`): after a sync, subscribers whose saved lines changed get a Web Push
  message (with the MTA's own headline when one line got worse). A GitHub Actions cron hits
  `/api/push/run/` every 10 minutes so changes go out even when nobody has the site open.

Nothing simulated is ever shown as live: if a feed can't be reached, the page says so.

## Frontend

- `map.js`: Leaflet map (canvas renderer). Lines that share tracks get their own "lane": each
  line is offset sideways in screen pixels by its position in its trunk group, recomputed on
  zoom. Faded lines go in their own pane whose opacity is set once, so overlapping faded
  lines don't add up. Line bullets mark each line's ends from zoom 11.
- Phones get a draggable bottom sheet (peek / half / full) instead of a side panel.
- `home.js`: the hub. Each card loads on its own with a timeout and its own error/retry
  state, so a slow feed never holds up the page.
- `places.js`: what stays on the device: saved places (Home, Work, others), recent trips,
  lines you ride most, preferences (step-free by default). `planUrl()` builds `/plan/` links.
- `profile.js`: the profile page.
- `reliability-card.js`: the Status page's history card.
- `shell.js` `getJSON()`: every request has a timeout (15 s; 35 s for trip planning), one
  retry after a dropped connection, timeout or 5xx, and a plain-language error. Pages set
  `<body data-ready>` once their main data has arrived (or failed), which the browser
  tests wait for, and nothing shows "Loading…" forever.
- `trip.js`: option cards with clock times (depart / arrive, live or scheduled),
  step-by-step directions, exits, live departures.
- `live-trains.js`: the trains layer on the map. Polls `/api/trains/` every 20 s and
  moves each marker along its track once a second between polls; stale trains are drawn
  hollow. Tapping a train shows its next stops and times.
- Station panel (`map.js`): tapping a station on the map opens its lines, status and the
  next trains each way with live countdowns.
- `journey.js`: journey mode for one trip option. It follows the trip stage by stage from
  the trip's times and, only if the rider turns it on, their location (kept on the
  device). It re-checks the lines still to ride every minute and arrivals every 30 s,
  and offers to re-plan from where you are if one of them gets a problem. A journey is
  kept on the device for up to 4 hours.
- `sw.js`: the service worker. On a slow connection it waits 8 s for the network, then
  answers with the saved copy marked `X-From-Cache`, which pages show as a "saved copy" note. App pages and rarely-changing data (`/api/map/`, line and exit
  lists, static files) are cached so the map opens offline; live endpoints are network-first
  and the page shows an "offline" banner when the connection drops.
- `i18n.js`: every visible string in English, Spanish, Chinese, Bengali, Haitian Creole and
  Russian; the tests check every language has every key with the same placeholders.
- `a11y.js`: read aloud (Web Speech API), text size, high contrast.

## Performance and hosting

- Render's free plan sleeps after 15 minutes without traffic and takes ~30–50 s to wake.
  For returning visitors the service worker shows the saved app after 8 s instead of a
  blank screen; the 10-minute push cron keeps the instance awake most of the time.
  The 10-minute push cron keeps it awake most of the time. A paid instance removes this.
- Static files are compressed and cached by whitenoise; `/api/map/` and line lists are
  cacheable and also kept by the service worker.
- The routing graph and data files load once per process (`lru_cache`); the timetable
  loads once per process in the background.
- gunicorn runs 2 workers. The feed cache is in memory per worker, so `/api/health/diagnostics/` can
  show `null` feed ages when it lands on a worker that hasn't fetched the feeds yet; the
  other worker's `/api/trains/` can still be fresh.
- `/api/trains/` returns every train in one response (~480 KB at a busy time), every
  20 s per open map. Smaller payloads or server-sent events are on the roadmap.

## Reliability history (`myapp/reliability.py`)

The MTA alerts feed only says what's wrong *now*, and alerts are deleted when they end. So
after each successful sync the app saves a snapshot of every line's status (at most every
5 minutes, kept 90 days; table `StatusSnapshot`, migration `0006`). `/api/reliability/?days=30`
reports, per line, the share of snapshots with delays/service changes and with planned
work, plus how many snapshots that rests on; the Status page waits for at least an hour of
data before showing numbers. This is our own sampling of the MTA's status feed, not the
MTA's official on-time performance, and both the API and the page say so.

## Database

Postgres on Neon (free, doesn't expire), via `DATABASE_URL`; SQLite locally. It holds
accounts, favorites, push subscriptions and synced alerts. The move from Render's
expiring Postgres is a one-time copy in migration `0005_copy_from_old_database`
(`db_copy.py`): with `OLD_DATABASE_URL` set it copies users who own saved data,
favorites and push subscriptions with the same ids, verifies the counts, and fixes the
id sequences; it only reads the old database and is safe to re-run. See
[neon-migration.md](neon-migration.md).
- Address search goes through our server so results are cached (24 h, in memory) and each
  visitor is limited to 30 searches a minute, which keeps us within Photon's fair-use policy.

## Security

- Security headers (`myapp/middleware.py`): HSTS and secure cookies in production,
  `Permissions-Policy` (location only for this site), `Cross-Origin-Opener-Policy:
  same-origin-allow-popups` (the Google sign-in popup must report back), and a
  Content-Security-Policy sent as **report-only**: browsers report anything it would block
  to `/api/csp-report/` (rate-limited log, URIs stored without query strings; only a count shows in diagnostics). Set
  `CSP_ENFORCE=1` to enforce it once a real Google sign-in has been checked with it on.
- Responses are gzip-compressed (`GZipMiddleware`); static files are pre-compressed by whitenoise.

- Secrets (`DJANGO_SECRET_KEY`, `PUSH_VAPID_SECRET`, `DATABASE_URL`) are environment
  variables on Render; nothing secret is in the repository.
- Sign-in is Firebase (Google); the backend verifies the ID token on every write.
- `/api/push/run/` only sends messages that are already due, so it is safe to call publicly.
- The geocoder only receives the text typed into the search box.

## Stations, station pages and strip maps (December 2026)

- **`/stations/`** (`stations.html`, `stations-page.js`, `stations.css`): a station finder.
  Search by name with line, borough and step-free filters; stations near you and your saved
  stations with live departures; accessible elevators out of service right now; every
  station A–Z by borough. It deliberately shows no line status (that's the Lines page).
- **`/station/<id>/`**: a departure board at the top (each direction's next six trains,
  destination, a countdown that ticks between the 30 s refreshes, clock time, when the MTA
  data is from), chips only for lines with a problem, **Changing trains here**
  (`transit.station_transfers`: platforms and stations joined inside the station, walk
  minutes, step-free or not), exits, the step-free way in (elevator/ramp entrances), alerts
  naming the station first, every stop its lines make, nearby stations (excluding its own
  platforms).
- **`/stops/`**: MTA-style strip maps from `/api/line/<route>/` (`transit.strip_map`). For
  each stop: `service` (`all_times`, `no_late_nights`, `late_nights`, `rush_hours`,
  `weekdays`, `part_time`) worked out from which hours the route's trips stop there on a
  weekday, a Saturday and a Sunday of the loaded timetable (so it reflects this week's
  planned work); `transfers` and `joined` (in-station passages); `ada`; `outage_names` (to
  match live elevator outages exactly); `terminal`. Stations named in a current alert for
  the line are marked (whole-name match only, labelled "Named in an alert"). Until the
  timetable has loaded the API answers without service times and is cached for 60 s
  instead of an hour.

## Live trains payload

`/api/trains/` takes `?bbox=s,w,n,e` (only trains whose track is inside the box) and
`?tol=` (simplify each track path with Ramer–Douglas–Peucker, at most ~200 m). The map asks
for its view padded by half a screen, with coarser paths when zoomed out, and fetches again
after you pan or zoom.

## Street navigation (December 2026)

The app guides you door to door along real streets; the subway is optional.

- **Travel modes.** The planner has *Walking* and *Subway + walking*. Walking asks `/api/walk/` only.
  Subway trips are also compared with walking (up to 5 km): when walking gets you there at least as
  soon (waiting included), the walk is shown first as "Walking is faster".
- **Walking routes** (`walking.py`, `/api/walk/?from=lat,lon&to=lat,lon`): the FOSSGIS public OSRM
  foot router (OpenStreetMap). Free, no key, but shared: at most one request a second from this
  server, 7-day cache, per-visitor limit. When it can't answer, the result is marked `estimated`
  and the app shows a straight-line "head north-east" guide, never fake turns.
- **Entrances and exits** (`transit.door`, `data/exits.json`): walks to and from stations go to the
  nearest street entrance (elevators/ramps on step-free trips), from all 2,120 MTA entrance rows.
  `.github/workflows/exits-data.yml` rebuilds the file (push a `data-exits-*` branch).
- **Addresses** (`geocode.py`): NYC GeoSearch + Photon while typing, Nominatim only on Enter.
  `places_api.py` adds `/api/reverse/` (GeoSearch, then Photon) to name a spot picked on the map, and
  `/api/nearby/?kind=cafe|restaurant|grocery|pharmacy|park|subway|atm|restroom` (Overpass API: 700 m
  radius, points rounded to ~100 m and cached for an hour, one query per 1.1 s server-wide).
- **Live navigation** (`nav-live.js`, maths in `nav-core.js`): full-screen view with an instruction
  banner (next manoeuvre, distance, street), time/distance/arrival at the bottom, and recenter,
  heading-up, overview, mute and end controls. GPS comes from `watchPosition` only while navigating;
  the blue dot shows accuracy and heading. Off-route needs three good fixes in a row further than
  max(30 m, 1.5 × accuracy), then reroutes at most every 12 s. Voice uses the browser's
  `speechSynthesis` (once at 60 m, again at the turn), and the screen wake lock keeps the phone on.
  Underground there's no GPS: boarding and getting off are confirmed with a tap, and stop-by-stop
  progress is labelled as estimated. A fix from before the ride is never reused for the last walk.
- **Limits.** Browsers stop GPS when the page is in the background, so navigation only follows you
  while the page is open. Heading-up rotates the raster map (labels turn with it). The street map is
  OpenStreetMap's tile server, whose policy is fine for light use; heavy traffic would need a tile
  provider or self-hosted tiles. If walking traffic outgrows the public router, the cheapest reliable
  option is a small self-hosted OSRM or Valhalla server for New York (about $10–20 a month).

## Buses (December 2026)

- **Data:** `myapp/data/bus.json.gz` (~1 MB) holds every MTA bus route (399 routes, 13,465 stops) from
  the free static GTFS feeds (five boroughs + MTA Bus Company). It's built in GitHub Actions: push a
  branch named `data-bus-*` and `.github/workflows/bus-data.yml` runs `manage.py build_bus_data` and
  pushes the file to `bus-out-<n>`; copy it to main. The schedule covers about three months
  (currently 2026-10-08 to 2027-01-02): rebuild it each MTA "pick" (quarterly). After its last date the
  planner uses the same weekday from inside the schedule.
- **Compacting:** each bus trip has its own running times, so trips over the same stops are grouped by
  the hour they start with a typical (median) running time; neighbouring hours within 90 s share a
  group. Planned times are within a minute or two of the printed schedule.
- **Planning:** loaded on the first trip that needs it (not at start-up; ~0.2 s on a laptop). For each
  trip only the bus lines stopping within 650 m of an address start or end are added to the RAPTOR
  search, with free walking transfers to subway stations within 400 m and other bus stops within
  200 m. Express buses (BM, BxM, QM, SIM, X: premium fare) are left out. Bus legs have the stop name,
  which side of the street to wait on (buses stop at the right-hand curb, so "eastbound side"), the
  stops with scheduled times, and a line on the map in bus blue.
- **Live bus times** need an MTA Bus Time key (free, but it needs a sign-up). Until there is one, bus
  legs say "scheduled". Public `/api/health/` reports bus readiness/expiry; diagnostics reports `buses` in full (loaded, patterns, dates covered).

## LIRR in the timed planner (December 2026)

`myapp/lirr.py` compiles the free LIRR GTFS (~2 MB) into the same format as the subway timetable,
saved as `data/lirr.json.gz` by the same `data-bus-*` workflow. (Compiling it on Render's 0.1 CPU
starved the health check and Render restarted the server, so the server only refreshes it itself
with `LIRR_DOWNLOAD=1`.) Rebuild it with the bus data when the LIRR changes its timetable. LIRR trains join each day's network. With the LIRR switched
on (`modes=subway,lirr`) they're always considered; otherwise an LIRR trip is only offered when it
arrives at least 10 minutes before the best subway/bus trip, because it needs its own ticket.
Live LIRR times aren't used in planning yet (the LIRR feed is free; a later step).

## Free services: limits and what to do if usage grows (December 2026)

| Service | Used for | Limit / policy | How the app respects it | If usage grows |
|---|---|---|---|---|
| FOSSGIS OSRM foot (routing.openstreetmap.de) | walking routes | ~1 request/s, fair use, attribution | one call at a time server-wide, ≤4 s queue, identical requests share a call, 10 m/7-day cache, pause 60 s after 3 failures, labelled estimate otherwise | self-host OSRM or Valhalla for NY (~2 GB RAM, ~$10–20/month VPS) or OpenRouteService/GraphHopper free keys (need sign-up) |
| NYC GeoSearch (NYC Planning) | address/place search | public, no stated limit | cached, per-visitor rate limit | same; it's NYC's own service |
| Photon (photon.komoot.io) | businesses/places while typing | fair use; refuses cloud servers | asked from the visitor's browser, 2.5 s timeout | self-host Photon (needs ~100 GB disk for planet; a US extract is smaller) |
| Nominatim (OSM) | full search on Enter only | 1 req/s, no autocomplete | only on Enter, cached | as Photon |
| Overpass API | nearby places | <10,000 queries/day, light queries | 700 m radius, rounded points, 1 h cache, 1.1 s spacing | self-host Overpass for NY, or precompute POIs into a file nightly |
| OSM tile server | street map tiles | light use only, attribution | browser cache, no prefetch | OpenFreeMap (free, vector) or self-hosted PMTiles (see docs/map-engine.md) |
| MTA GTFS / GTFS-RT | subway, bus, LIRR schedules and live trains | free, no key | compiled offline (buses, LIRR) or once a day (subway) | — |
| MTA Bus Time | live bus positions | free key (needs sign-up) | **not used yet** | add the key as `MTA_BUS_TIME_KEY` |

Live bus times (`myapp/bustime.py`, `/api/bus-arrivals/?stop=&route=`): MTA Bus Time SIRI
StopMonitoring, used when the `MTA_BUS_TIME_KEY` environment variable is set on Render (the key
stays on the server). Answers are cached 30 s per stop. Without a key the endpoint says
`{"live": false}` and bus legs keep their scheduled times.

## External API audit (December 2026)

Every outside service, how often we call it, and what happens when it fails. Keys never reach the browser:
`MTA_BUS_TIME_KEY` lives only in Render's environment and is read in `bustime.key()`; no response includes it (tested).

| Service | Called from | Cache / dedup | Rate limit protection | When it fails |
|---|---|---|---|---|
| MTA subway GTFS-RT (8 feeds) | server, `arrivals.py` | 30 s per feed, shared by all visitors | one fetch per feed per 30 s | trips fall back to the timetable; cards say "Scheduled" |
| MTA Bus Time SIRI StopMonitoring | server, `bustime.arrivals` | 30 s per stop | `/api/` 600/min per IP | `{"live": false}`; schedule shown |
| MTA Bus Time GTFS-RT vehiclePositions | server, `bustime.fleet` | whole fleet once per 30 s, single-flight lock | one call per 30 s for the whole site | last good fleet kept; buses older than 3 min dropped; map says "couldn't load" |
| MTA Bus Time SIRI VehicleMonitoring | server, `bustime.vehicle_details` (tap on a bus) | 30 s per vehicle, max 1,000 entries | only on tap | popup keeps the short version |
| OSRM (walking routes) | server, `walking.py` | key rounded to ~10 m, in-flight dedupe | pause after 3 failures | straight dotted line marked "estimated" |
| NYC GeoSearch | server, `geocode.py` | per query | — | Photon (browser) still answers |
| Photon (search suggestions) | browser | — | 60 s pause after a failure (server side) | GeoSearch results only |
| Overpass (nearby places) | browser | — | hedged: 3 mirrors, 30 s cap | "couldn't load nearby places" |
| OSM tiles | browser | browser cache | — | lines drawn on a plain map |

Freshness rules: anything live says where it came from and how old it is (bus popups: "Position reported 40 s ago · MTA Bus Time");
nothing cached is ever presented as live. Bus markers older than 90 s are drawn faded and dashed.

Map layers (`map-layers.js`) only request data when zoomed in: live buses from zoom 13 (grouped into counted bubbles below 15),
bus stops and subway entrances from zoom 16 (the server refuses wider boxes). Polling pauses when the tab is hidden.

## Fares (`myapp/fares.py`)

Researched from MTA pages, December 2026: $3.00 subway and local/SBS bus, $7.25 express bus. One free transfer within 2 hours
(subway↔bus, bus↔bus); leaving the subway and re-entering is a new fare, except the out-of-system pairs (Lexington Av/59 St ↔
Lexington Av/63 St, Junius St ↔ Livonia Av). Local → express pays the $4.25 difference; express → local is free.
OMNY weekly cap: $35, or $67 including express buses. LIRR is a separate ticket, not counted. Each card shows the trip total
and each ride says what it costs. The router adds a 20-minute penalty for leaving the system mid-trip, so a free in-station
transfer wins unless the street walk is much faster.

## Multimodal routing notes

Bus patterns are split by time of day in the GTFS (a route has ~27 patterns), so the planner keeps only patterns with a trip
from 30 minutes before to 3 hours after the departure and gives the start and the end up to 140 each. Before this, a busy hub
at one end (Parkchester: 237 patterns) crowded out the only buses at the other. If no stop is within 650 m, it searches 4 km.
Not modelled yet: the Staten Island Ferry, AirTrain JFK, the NYC Ferry and Citi Bike, so Staten Island ↔ Manhattan and
airport terminals get poor or no answers. Express buses are excluded from routing (their fares are still computed correctly).
