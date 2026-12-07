# Audit and roadmap

Last reviewed: December 2026.

## Where things stand

**Works today (live at https://nyc-transit-hub-bwtw.onrender.com):**

- Live line status from MTA alerts, with planned work kept separate from current problems.
- Map with real GTFS track shapes, lines side by side on shared track, problem outlines,
  map styles (automatic, street, dark, lines only), full screen, bottom sheet on phones.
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
| Routing | Scheduled travel times, not a timetable | Needs the full GTFS timetable (phase 2) |
| Routing | No night / weekend service patterns | Same |
| Routing | JFK and LaGuardia need AirTrain / buses | No data in the app yet (phase 3) |
| Map | No live train positions | Estimated from GTFS-realtime trip updates (phase 2) |
| Data | Exit street names come from an older MTA release | Refresh with the current dataset when Chrome can fetch it |
| Hosting | Free Render instance sleeps | Cron keeps it mostly awake; paid plan fixes it |
| Database | Shares BinWise's free Render Postgres, which expires | Move to Neon (free, doesn't expire) |

## Roadmap

**Phase 1: core trip planning, mobile, offline (done)**
Labelled alternatives, avoid lines, live disruptions in routing, address search, time
controls, exits and transfers, bottom sheet, map styles, offline caching, docs.

**Phase 2: real time on the map, real timetables**
- Estimated train positions from GTFS-realtime (interpolated between stops, clearly marked
  as estimates), animated and refreshed every 30 s.
- Time-dependent routing (RAPTOR) over the full GTFS timetable: real waits, night and
  weekend service, "arrive by" that knows when trains run.
- Server-sent events for live updates instead of polling.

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
- **Redis, PostGIS, background workers**: at today's traffic the in-memory caches and a
  2,400-state graph are faster and free. They become worth it with multiple server
  instances or the full timetable (phase 2).
