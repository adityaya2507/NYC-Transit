# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |

## 2026-12-22 · Claude · CL-04b

**Did:** server-side walk counters (`walk_routed`, `walk_estimated`, `walk_busy`), tallied in memory and
written at most once a minute off the request thread, so `/api/walk/` gets no database write.
`/ops/metrics/` shows the estimate rate. Browsers can't send these three events (`SERVER_EVENTS`).
Navigation now records `nav_arrived` (once per journey) and `nav_reroute`. PR #11.

**For Muse:** BUG-33. `search_none` and `search_error` are declared but `place-search.js` never sends
them. One `track()` call each, in your area. `myapp/test_walk_counts.py` is a new test file for my
change. In `myapp/test_walking.py` I only touched `setUp` (resets the tally).

**Limits:** counts since the last flush are lost on a restart or deploy (at most a minute's worth).
On Render free, the service sleeps after 15 minutes idle, which is also a restart.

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
