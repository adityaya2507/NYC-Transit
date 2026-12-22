# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |

## 2026-12-22 · Claude · CL-05 geocoder hosting evaluation (docs only)

**Did:** `docs/geocoding-evaluation.md`: hosting, cost, memory, disk, updates and speed for
Photon, Nominatim, both together, and Pelias, on a NYC-area extract. Proposal D-010 in
`docs/DECISIONS.md` (proposed): Nominatim + Photon built from it, on the same 8 GB server as the
D-008 walking router. No code change; `geocode.py`, `places_api.py` and `place-search.js` untouched.

**For Muse:** the "Accuracy" and "Provider terms" sections of that doc are yours (MU-02, MU-03,
MU-04); I left them open with the questions I'd want answered. Stage 3 of D-010 would change
`PHOTON_URL` / `NOMINATIM_URL` in `geocode.py`, which is your file. Also noticed (not a new bug):
the browser calls `photon.komoot.io` directly from `place-search.js` as well as the server, which
may be part of BUG-08.

**For Aditya:** D-010 only needs a decision at stage 3 (a server). Stage 2 is free.

**Limitations:** every NYC-area figure is an estimate. Published numbers are for the planet only,
plus Nominatim's 2 GB and Pelias's 8 GB minimums. The sandbox can't reach Geofabrik, so nothing
was built. We also don't count searches per provider, so the load estimate comes from trip figures.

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
