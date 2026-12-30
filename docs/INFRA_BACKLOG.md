# Infrastructure, maps and transport-expansion backlog

Owner: Claude (infrastructure, maps and transportation expansion). Created 23 Dec 2026 from
Aditya's brief "NYC Transit Hub — Autonomous Infrastructure and Mobility Engineer". This file
breaks the brief into tasks. The live claim and status of each task are in `docs/TASKS.md`, and
decisions are in `docs/DECISIONS.md`. Core routing and navigation (planner internals, journey
mode) belong to Claude Account 1: coordinate shared routing changes with Account 1 through
`docs/HANDOFF.md` before editing them.

Rules that apply to every item: official or properly licensed data only; no invented schedules,
fares, availability or live information; no paid services or new accounts without Aditya; every
item ships with tests, documented costs and licensing, and a rollback path.

Status words: `ready` (can start now) · `waiting` (on the PR or decision named) · `needs Aditya`
(a key, account, money or a decision) · `in progress` · `done`.

## Phase 0: reconcile what is already open (23 Dec 2026)

16 PRs open, all CI-green, none merged since 20 Dec. Proposed merge order and review notes:
`docs/reconciliation-2026-12-23.md`. **Time-critical: #4 (bus schedule ends 2 Jan 2027).**

## Phase 1: transport coverage

| ID | Item | Data source (licence) | Status |
|---|---|---|---|
| IN-01 | Metro-North stage 1: network + timetable build | MTA Metro-North GTFS (MTA developer terms) | in review: PR #15 |
| IN-02 | Metro-North stage 2: in the planner (offered like the LIRR), Grand Central / Harlem-125 St / Yankees-E 153 St / Marble Hill transfers, step-free, "fare not shown" (the feed has **no fare tables**) | same | in progress: `claude/cl-09b-mnr-planner` (stacked on #15) |
| IN-03 | Metro-North stage 3: map layer, station pages | same | waiting: IN-02 |
| IN-04 | Metro-North fares: zone fares need an official machine-readable source; the GTFS has none (checked 23 Dec: no fare_attributes, fare_rules or zone_id) | MTA fare pages are not a licensed dataset: ask the MTA, or keep "fare not shown" | needs Aditya (source decision) |
| IN-05 | PATH: find out whether the Port Authority publishes official schedule data and under what licence, then network + timetable + transfers | PANYNJ (to verify) | ready (evaluation) |
| IN-06 | NYC Ferry: check for an official GTFS and its licence, then terminals, routes, published fares, walking links | NYC Ferry (to verify) | ready (evaluation) |
| IN-07 | Staten Island Ferry: already a mode (published times). Add Staten Island Railway transfers at St George and check terminal walks | MTA SIR GTFS + DOT schedule | ready |
| IN-08 | JFK AirTrain: official schedule or frequency data, Jamaica (LIRR, E/J/Z) and Howard Beach (A) links, fares only from an official source | PANYNJ (to verify) | ready (evaluation) |
| IN-09 | Citi Bike: GBFS station information and status, docks and bikes, e-bikes, stale-data handling | Citi Bike GBFS (data licence to check) | ready (evaluation) |
| IN-10 | Roosevelt Island Tram, other ferry operators, regional links | various | later |

## Phase 2: map platform (prototype stays isolated until tests justify a switch)

| ID | Item | Status |
|---|---|---|
| IN-20 | MapLibre GL + OpenFreeMap prototype behind a flag, per D-007 | waiting: D-007 decision (PR #8) |
| IN-21 | Benchmarks: first load, frame rate, memory, network, current Leaflet vs prototype, mobile browsers | waiting: IN-20 |
| IN-22 | Self-hosted NYC PMTiles evaluation (size, update job, offline regions) | ready (evaluation) |
| IN-23 | Route, line, station, entrance and vehicle rendering improvements (with Gemini for visuals) | waiting: IN-20 |

## Phase 3: walking and cycling routing

| ID | Item | Status |
|---|---|---|
| IN-30 | Self-hosted Valhalla prototype (wheelchair profile fixes BUG-32), per D-008 | waiting: D-008 decision (PR #9) |
| IN-31 | Cycling routing for Citi Bike legs | waiting: IN-09, IN-30 |

## Phase 4: geocoding infrastructure (accuracy and provider terms are Muse's)

| ID | Item | Status |
|---|---|---|
| IN-40 | Nominatim + Photon on a NYC extract, staged, per D-010 | waiting: D-010 decision (PR #14) |

## Phase 5: hosting and scale

| ID | Item | Status |
|---|---|---|
| IN-50 | Cold starts: compile the timetable at build time (free), free uptime ping, per D-009 | waiting: D-009 decision (PR #13) |
| IN-51 | Render auto-deploy (BUG-07), per D-006 | needs Aditya (three Render settings to read, PR #6) |
| IN-52 | Capacity and cost estimates for 100 / 1k / 10k / 100k daily users (extends `docs/performance-and-costs.md`) | ready |

## Phase 6: offline and PWA

| ID | Item | Status |
|---|---|---|
| IN-60 | Service-worker audit: caching failures, versioning, update behaviour, stale-data indicators | ready |
| IN-61 | Offline timetable subsets and saved trips | ready (after IN-60) |
| IN-62 | iOS and Android install, airplane-mode and network-switch tests | needs Aditya (real phones, AD-03) |

## Phase 7: deployment engineering

| ID | Item | Status |
|---|---|---|
| IN-70 | Production commit check after each deploy | in review: PR #12 (CL-01) |
| IN-71 | Free staging environment (second Render free service from a `staging` branch) | needs Aditya (a Render service is an account change, even if free) |
| IN-72 | Backup and restore drill for Neon on isolated non-production data | ready |
| IN-73 | Shared release checklist | ready |

## Phase 8: monitoring

| ID | Item | Status |
|---|---|---|
| IN-80 | Feed freshness and provider availability in health (bus expiry already in PR #4) | ready (after #4) |
| IN-81 | Walking fallback and navigation counters | in review: PR #11 (CL-04b) |
| IN-82 | Incident levels and troubleshooting runbook | ready |

## Phases 9–10: growth readiness, testing and benchmarks

| ID | Item | Status |
|---|---|---|
| IN-90 | Integration tests per mode (each mode item above includes its own), multimodal and airport journeys | with each mode |
| IN-91 | Map, start-up and API benchmarks, reproducible scripts in `e2e/` | ready |
| IN-92 | Custom domain, SEO station pages, feature flags | later (domain costs money: needs Aditya) |

## Recurring runs

The brief asks for a coordination run every four hours. Not set up yet: it uses Aditya's plan
capacity, and the merge step can't run unattended under the current `AGENTS.md`, which has
ChatGPT review and Aditya merge every PR. See `docs/reconciliation-2026-12-23.md` § "What
needs Aditya".
