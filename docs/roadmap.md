# Audit and roadmap

Last reviewed: December 2026.

## Where things stand

**Works today (live at https://nyc-transit-hub-bwtw.onrender.com):**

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
| Live data | Feed cache is per gunicorn worker, so `/api/health/` can show `null` feed ages while trains are live | Shared cache (or one worker) if it matters |
| Routing | LIRR trips still use typical times | Add LIRR to the timetable |
| Data | Exit street names come from an older MTA release | Refresh with the current dataset when Chrome can fetch it |
| Hosting | Free Render instance sleeps | Cron keeps it mostly awake; paid plan fixes it |
| Database | Old Render Postgres still referenced as `OLD_DATABASE_URL` | Neon copy is migration 0005; remove the variable after a week ([steps](neon-migration.md)) |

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
