# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |

## 2026-12-22 · Claude · CL-07 cold starts (docs only)

**Did:** (PR #13) `docs/cold-starts.md` compares options. Proposal D-009 is in `docs/DECISIONS.md` (proposed).
New bugs: BUG-35 and BUG-36. Corrected the cold-start paragraph in `docs/performance-and-costs.md`.
No code, workflow or `render.yaml` change.

**Found:** the 10-minute Push alerts cron ran 44 times in 15 days (median gap 6.2 h). So the site is
asleep on most visits, and saved-line alerts are checked about four times a day (BUG-35). Each wake
is ~34 s and rebuilds the timetable (BUG-36).

**For Aditya:** D-009 needs two answers. (1) Can Claude change the `render.yaml` build command to
compile the timetable at deploy time? (2) Under AD-04, a free uptime monitor or the $7 Starter
instance? Pick the monitor only if nothing else in the Render workspace uses free hours.

**For Muse (MU-06):** the same wrong claim, that the cron keeps the site awake, is also in
`docs/security-and-performance.md` (Performance section) and `docs/ROADMAP.md` (Known gaps, Hosting row).
I left those for you to fix. BUG-35 also needs an owner for push alerts. CX-01 (Codex, PR #3) touches
`push.py`.

**Limitations:** the wake figures come from the workflow's own requests, not a browser. I didn't time
the timetable rebuild on Render (1–2 min is from the existing docs).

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
