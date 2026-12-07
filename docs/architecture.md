# Architecture

How NYC Transit Hub is put together, and why.

## Overview

```
Browser (vanilla ES modules, Leaflet)            Django app on Render (gunicorn + whitenoise)
──────────────────────────────────────           ───────────────────────────────────────────────
map.js / trip.js / station-page.js   ──HTTP──▶   /api/trip      transit.py   (routing engine)
dashboard.js / stops.js                          /api/line      transit.py
sw.js (offline cache, push)                      /api/exits     transit.py
                                                 /api/arrivals  arrivals.py  ──▶ MTA GTFS-realtime (protobuf)
                                                 /api/status    mta.py       ──▶ MTA alerts JSON ─▶ Postgres
                                                 /api/geocode   geocode.py   ──▶ Photon (OpenStreetMap)
                                                 /api/push/*    push.py      ──▶ Web Push (VAPID)
Static data, built offline and committed:
  data/stations.json  (MTA station list)   data/transit.json (GTFS shapes, stop order, times)
  data/exits.json     (MTA entrances)
```

There is no build step for the frontend; each page loads a few small ES modules. The
backend is a single Django app with plain JSON endpoints.

## Data pipeline

| File | Built by | From |
| --- | --- | --- |
| `data/stations.json` | `import_stations` | data.ny.gov MTA Subway Stations (39hk-dx4f) |
| `data/transit.json` | `build_transit_data --gtfs-dir … [--lirr-dir …]` | MTA static GTFS (`gtfs_subway.zip`, `gtfslirr.zip`) |
| `data/exits.json` | `build_exits --entrances … --corners …` | MTA Subway Entrances and Exits (i9wp-a4ja), plus the older release that names street corners |

`build_transit_data` keeps one stop pattern per pair of end stations (the trip closest to
midday, so night-time routings don't leak in), drops stops a line doesn't make by day,
stores everything in the northbound ("N") order, and simplifies each track shape with
Douglas–Peucker (8 m tolerance) while **always keeping the point nearest each station**,
so a trip can be cut out of the shape exactly between two stops.

## Routing (`myapp/transit.py`)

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

**What it isn't (yet):** times are scheduled travel times, not a full timetable, so the
planner doesn't know that a line isn't running at 3 a.m. or that a train leaves every 12
minutes. The live "departs in" times on each step come from GTFS-realtime and are shown
separately. A time-dependent search (RAPTOR / Connection Scan over the full GTFS timetable)
is the next step for routing; see the roadmap.

## Live data

- **Arrivals** (`arrivals.py`): the eight subway GTFS-realtime feeds (plus LIRR) are fetched
  in parallel, parsed with `gtfs-realtime-bindings`, indexed by stop, and cached for 30 s
  in memory. Every response carries `updated` (when the feed was read) and `available`.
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
- `trip.js`: option cards, step-by-step directions, exits, live departures.
- `sw.js`: the service worker. App pages and rarely-changing data (`/api/map/`, line and exit
  lists, static files) are cached so the map opens offline; live endpoints are network-first
  and the page shows an "offline" banner when the connection drops.
- `i18n.js`: every visible string in English, Spanish, Chinese, Bengali, Haitian Creole and
  Russian; the tests check every language has every key with the same placeholders.
- `a11y.js`: read aloud (Web Speech API), text size, high contrast.

## Performance and hosting

- Render's free plan sleeps after 15 minutes without traffic and takes ~30–50 s to wake.
  The 10-minute push cron keeps it awake most of the time. A paid instance removes this.
- Static files are compressed and cached by whitenoise; `/api/map/` and line lists are
  cacheable and also kept by the service worker.
- The routing graph and data files load once per process (`lru_cache`).
- Address search goes through our server so results are cached (24 h, in memory) and each
  visitor is limited to 30 searches a minute, which keeps us within Photon's fair-use policy.

## Security

- Secrets (`DJANGO_SECRET_KEY`, `PUSH_VAPID_SECRET`, `DATABASE_URL`) are environment
  variables on Render; nothing secret is in the repository.
- Sign-in is Firebase (Google); the backend verifies the ID token on every write.
- `/api/push/run/` only sends messages that are already due, so it is safe to call publicly.
- The geocoder only receives the text typed into the search box.
