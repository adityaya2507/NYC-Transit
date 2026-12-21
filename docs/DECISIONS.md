# Decisions

Architectural and product decisions, newest first. Anything that costs money, adds a provider or
account, changes the data sources, or changes how production runs is `proposed` until Aditya
approves it. Format: context → options → decision → consequences.

## D-007 · 2026-12-21 · Map engine: move to MapLibre GL + OpenFreeMap, staged · proposed (needs Aditya)

Context: CL-03, `docs/map-engine-evaluation.md`. D-003 keeps Leaflet unless there is a
demonstrated technical reason. The reason: OSM's tile policy (BUG-10) forbids offline use and lets
the OSMF block the app without notice, and raster labels turn upside-down in heading-up navigation.
Options: (A) stay on Leaflet + OSM raster; (B) MapLibre GL JS + OpenFreeMap vector tiles, free, no
key; (C) MapLibre + a self-hosted NYC PMTiles extract, which needs a host with range requests
(new account or a second Render service). Leaflet + protomaps-leaflet was looked at and dropped.

Proposal: B, staged and behind a flag (`/map/?map=gl`) until Lighthouse on slow 4G shows it is no
worse than today; Leaflet + OSM stays as the no-WebGL fallback. C only after Aditya picks a host.
Do the progressive-loading work (line shapes, stations in view) regardless: most of today's ~1 s
TBT on `/map/` and `/plan/` is our own drawing, not the engine.

Consequences: ~380 KB more gzipped JS on map pages; ~7–8 working days in several PRs; CSP change in
`myapp/middleware.py` (Muse); OpenFreeMap terms to be confirmed by Muse (MU-03); start after PRs
touching `map.js` (#2, #5) merge. Nothing changes until this is accepted.

## D-004 · 2026-12-20 · Multi-agent workflow · accepted (Aditya)

Aditya (founder, decides), ChatGPT (strategy, review), Claude and Muse (implementation) work
from this repository. Rules in `AGENTS.md`; work is claimed in `docs/TASKS.md`. Feature branches
and pull requests; nothing reaches `main` or production without review and Aditya's approval.
Ownership: Claude does routing, navigation, map rendering, modes, infrastructure and deploys;
Muse does security, search, provider policy, regression tests, licensing and docs.

## D-003 · 2026-12 · Map stays on Leaflet for now · accepted (Aditya)

Keep Leaflet unless there is a demonstrated technical reason to migrate (stated by Aditya in the
navigation brief). CL-03 evaluates MapLibre + OpenFreeMap / PMTiles; any migration needs a new
decision here.

## D-002 · 2026-12 · No paid services without approval · accepted (Aditya)

Free tiers and open data only unless Aditya approves. Keys are added by Aditya in Render's
environment (e.g. `MTA_BUS_TIME_KEY`), never by an agent.

## D-001 · 2026-12 · Hosting: Render free web service + Neon Postgres · accepted

Free plan, sleeps after 15 min idle (BUG-06). Cost estimates for 100 / 1k / 10k daily users are in
`docs/performance-and-costs.md`.
