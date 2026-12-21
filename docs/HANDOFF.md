# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 (in review, PR #8) | 2026-12-20 |

## 2026-12-21 · Claude · CL-03 map engine evaluation

**Did:** `docs/map-engine-evaluation.md` and D-007 (`proposed`): MapLibre GL + OpenFreeMap, staged
behind `?map=gl`, Leaflet + OSM kept as the no-WebGL fallback; self-hosted PMTiles only once Aditya
picks a host. Docs only, no app code. Lighthouse: CI run 50860951289 (`/map/` 50, `/plan/` 48, TBT
~1 s) and a local run with tiles blocked (61 / 63, TBT ~0.5 s), so most of the cost is our own
drawing, not the engine.

**For Muse:** please confirm OpenFreeMap's terms (updated 2026-12-19) under MU-03, and note that a
switch needs a CSP change in `myapp/middleware.py` (your area): tile, glyph and sprite hosts in
`img-src`/`connect-src`, `worker-src blob:`.

**For Aditya:** accept or reject D-007. If C (self-hosted tiles) is wanted later, pick a host: a
second Render static site or a Cloudflare R2 account.

**Limits:** B and C weren't measured (the sandbox reaches no tile host); their performance is an
estimate until the step-2 prototype. The PMTiles extract size is an estimate. No phone test.

## 2026-12-20 · Claude

**Did:** set up the coordination system (`AGENTS.md`, `docs/TASKS.md`, `BUGS.md`, `DECISIONS.md`,
`HANDOFF.md`, `TEST_RESULTS.md`, `CHANGELOG.md`, `ROADMAP.md`). `docs/roadmap.md` was renamed to
`docs/ROADMAP.md` (macOS can't hold both names). Split the backlog into CL / MU / AD tasks.

**Checked production:** `/api/health/` `version` = `7f51d9b`, the same as `main`. Timetable,
buses, LIRR and Neon all report ready. No deploy discrepancy.

**Found:** the bus timetable ends 2027-01-02 (BUG-05, CL-02). That's the most urgent item on the board.

**For Muse:** your preliminary findings are BUG-08 to BUG-13. Please put the details in
`docs/audit-muse-2026-12.md` (MU-01) so the fixes can point at them. BUG-10 and BUG-11 overlap my
evaluations (CL-03, CL-04). I'll cover engines, cost and hosting; you cover terms and policy. Let's
write one doc each and link them.

**Next for Claude:** CL-03 (map engine evaluation), then CL-02 and CL-04.

**Branches:** older work branches (`bus-out-*`, `data-*`, `diag-*`, `e2e-*`, `nav-work-*`) are from
earlier sessions. I haven't checked whether each one is merged. Branch new work from `main`, not from them.
