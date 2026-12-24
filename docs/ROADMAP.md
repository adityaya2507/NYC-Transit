# Roadmap

Owner of priorities: Aditya. Order reviewed by ChatGPT (GP-02). Work items live in
`docs/TASKS.md`; this file says what comes in what order and why.

Last updated: 2026-12-20 (Claude, from the Session B report and Muse's preliminary audit).

## Now: keep production correct and compliant

1. Bus timetable refresh before it expires on 2027-01-02 (CL-02, BUG-05).
2. Provider-policy fixes: duplicate Photon calls, Nominatim autocomplete, OSM tiles, walking
   router terms (MU-03, BUG-08 to BUG-11).
3. CI permissions and deploy reliability (MU-05, CL-01, CL-08).
4. Trip alternatives and search gaps users hit (CL-06, MU-04).

## Next: decide the infrastructure (evaluations first, no migration without a decision)

- Map engine: Leaflet + raster vs MapLibre + OpenFreeMap vs self-hosted NYC PMTiles (CL-03).
- Walking router: public service vs self-hosted (CL-04).
- Geocoder: public services vs self-hosted (CL-05 infra, MU-02/03 accuracy and terms).
- Hosting: cold starts and the paid-instance question (CL-07, AD-04).

## Later: more of the city

- Metro-North, PATH, NYC Ferry, then Citi Bike (CL-09).
- Live bus features with the Bus Time key: occupancy, missed-bus recovery (CL-11).
- Favourite stops and routes, commute schedules (U1).
- Public beta: landing page after privacy/terms review (D1, MU-09).

---

# Product audit (December 2026, carried over from the old `docs/roadmap.md`)


Last reviewed: December 2026.

## Where things stand

**Works today (live at https://nyc-transit-hub-bwtw.onrender.com):**

- A home hub: "Where to?" from your location, shortcuts to Home/Work, a live network meter,
  disruptions, stations near you with live departures, your commute, saved stations, recent
  trips and a visitor guide. Separate Plan, Explore, Status, Stations and Profile pages,
  with a bottom tab bar on phones; new brand, light/dark themes and design system.
- Profile: saved places, commute, lines you ride most, saved stations, trip history,
  alert and step-free preferences, clear-my-data (personal data stays on the device).
- Line reliability history (how often each line had problems over 30 days), collected from
  the moment it was deployed.

- Live line status from MTA alerts, with planned work kept separate from current problems.
- Map with real GTFS track shapes, lines side by side on shared track, problem outlines,
  map styles (automatic, street, dark, lines only), full screen, bottom sheet on phones.
- Live trains on the map: estimated positions from GTFS-realtime, moving along the real
  track, refreshed every 20 s, marked stale when a feed goes quiet. Tap a train for its
  next stops.
- Station panel on the map: tap a station for its lines and next trains with countdowns.
- Timetable routing (RAPTOR) over the MTA's full GTFS timetable, with live trains replacing
  scheduled ones: real waits, night and weekend service, delays and cancellations, and
  "arrive by" that knows when trains run. Falls back to typical times while the timetable loads.
- Journey mode: follow one trip step by step, optionally with your location, with an offer
  to re-plan if a line you still have to ride gets a problem.
- Trip planner: stations, addresses and landmarks, or your location; up to four labelled
  options (fastest, fewest transfers, least walking, avoids delays); step-free option;
  avoid lines; prefer a line; leave now / depart at / arrive by; live "departs in" times;
  every stop with minutes; how to change trains; which exit to take; shareable links.
- Station pages: live next trains, every stop each line makes, exits on a map,
  accessibility and elevator outages, nearby stations.
- Stops page, saved lines and stations (Google sign-in), commute card, push alerts.
- Six languages, read aloud, text size, high contrast, installable, works offline for the map.

**Known gaps:**

| Area | Gap | Why / plan |
| --- | --- | --- |
| Routing | JFK and LaGuardia need AirTrain / buses | No data in the app yet (phase 3) |
| Map | Train positions are estimates (the subway feeds have no GPS) | Shown as estimates; nothing better is published |
| Map | `/api/trains/` sends every train (~480 KB) every 20 s | Filter to the visible area or send changes only; server-sent events |
| Live data | Feed cache is per gunicorn worker, so `/api/health/diagnostics/` can show `null` feed ages while trains are live | Shared cache (or one worker) if it matters |
| Routing | LIRR trips still use typical times | Add LIRR to the timetable |
| Data | Exit street names come from an older MTA release | Refresh with the current dataset when Chrome can fetch it |
| Hosting | Free Render instance sleeps | Cron keeps it mostly awake; paid plan fixes it |
| Database | Old Render Postgres may still be set as `OLD_DATABASE_URL` | `/api/health/diagnostics/` (staff/token) shows `database.provider` and `old_database_configured`; remove the variable once Neon is confirmed ([steps](neon-migration.md)) |
| Security | Content-Security-Policy is report-only | Switch on with `CSP_ENFORCE=1` after checking Google sign-in with it enforced |
| Personal | Saved places and trip history live on one device | Sync them to the account (needs a small model + API) |
| Reliability | History starts at deployment; our sampling, not MTA on-time data | Grows automatically; MTA's official metrics could be added from data.ny.gov |

## Roadmap

**Phase 1: core trip planning, mobile, offline (done)**
Labelled alternatives, avoid lines, live disruptions in routing, address search, time
controls, exits and transfers, bottom sheet, map styles, offline caching, docs.

**Phase 2: real time on the map, real timetables (done, December 2026)**
- Estimated train positions from GTFS-realtime (interpolated along the track between
  stops, marked as estimates), animated every second and refreshed every 20 s.
- Time-dependent routing (RAPTOR) over the full GTFS timetable, merged with live trains:
  real waits, night and weekend service, "arrive by" that knows when trains run.
- Station panel with live countdowns, journey mode, timed trip cards.
- Database moved from Render Postgres to Neon (one-time copy, migration 0005).
- Not done, carried forward: server-sent events instead of polling, and a smaller
  trains payload.

**Phase 2.5: product redesign and hardening (done, December 2026)**
- Home hub, Plan/Explore split, Profile, mobile tab bar, brand and design system, dark mode.
- Timeouts, retries, error states with retry, saved-copy notices, gzip, security headers,
  fuller health check, CSP reporting.
- Map: direction arrows, express trains, collapsible key; journey timeline.
- Routing: step-free platform fix, random-route realism tests.
- Real-browser test suite (Chromium, WebKit, Firefox; phone/tablet/desktop; light/dark;
  offline, slow 3G, large text) with axe accessibility scans and Lighthouse, in CI.

**Phase 3: personal and multimodal**
- Saved places (home, work, school) and commutes in the account, with alerts for
  disruptions and elevator outages on those trips.
- Buses (MTA Bus Time needs a free API key), PATH, NYC Ferry, Citi Bike (GBFS, free),
  AirTrain; LIRR is built and switched off for now.
- OMNY fare calculator: $3.00 a ride, free subway↔bus transfers within 2 hours, and the
  weekly fare cap (rides after the 12th in 7 days are free).

**Phase 4: assistant and analytics**
- AI transit assistant that calls the real routing engine and live feeds as tools. Needs a
  paid LLM API key (OpenAI or Anthropic); without one it stays off.
- Delay history and station reliability, collected from the alerts we already sync.

## Not done on purpose

- **Satellite and 3D maps**: free satellite tiles don't allow this kind of use, and
  Mapbox/Google need paid keys. The lines-only style covers the "schematic" use.
- **Redis, PostGIS, background workers**: at today's traffic the in-memory caches, the
  compact timetable (~7,000 patterns in memory) and a background thread to build it are
  fast and free. A shared cache becomes worth it with more server instances.
