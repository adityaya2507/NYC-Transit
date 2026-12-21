# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |

## 2026-12-21 · Claude · CL-08 (BUG-07)

**Did:** PR #6 (docs only) on `claude/cl-08-render-auto-deploy`, `docs/deploy-and-rollback.md`
§ Auto-deploy. From the repo side, the CI checks on `main` pass (AWS deploy job skipped, which
Render counts as passing), no skip keywords, and `render.yaml` sets no trigger. So the cause is in
Render's settings. Most likely the service is linked by public URL, or the Render GitHub app can't
see this fork. Proposal D-006: link through the GitHub app, Auto-Deploy "On Commit".

**Needs Aditya (AD-06):** the three dashboard checks in that section. I can't open Render or the
live site from the workspace. `render.yaml` is unchanged on purpose: adding `autoDeployTrigger`
would change a production setting on the next Blueprint sync.

**Found:** BUG-21. Scheduled `Push alerts` runs put `check` runs on `main`'s newest commit and
sometimes fail with 502 while Render wakes up. That only matters if Auto-Deploy is set to
"After CI Checks Pass". A retry in that workflow would be a workflow change, so Muse (MU-05)
should do it or agree to it first.

**Numbering:** D-006 and BUG-21 assume the CL-12 branch's D-005 and BUG-14 to BUG-20 merge first.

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
