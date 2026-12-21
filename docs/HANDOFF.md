# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |

## 2026-12-21 · Claude · CL-06 (BUG-01)

**Did:** PR #5 on `claude/cl-06-trip-alternatives`. The timed planner now offers a second line
where one exists. Clark St → Lucky Strike (W 42nd) used to give one card (the 2). Now it gives the
2/3 and the A/C (walk to High St). Cause: the "another line" search skipped only route `2`, so it
found the same trip on the `3`, which merges into the same card. Fix in `myapp/planner.py`:
`_same_ride_lines`, `_nearby_starts`, a "different line" slot in `_choose`, and a first walk leg
from station to station.

**Not reproduced:** Clark St → Bellerose already gives 2 to 4 options on the 2017 test timetable.
The workspace can't reach the MTA feed or production, so I couldn't re-check either case on the
current timetable. Aditya or Muse: please re-check both on the live site after a deploy.

**Overlap:** PR #2 (CL-12) and PR #4 (CL-02) also edit `myapp/planner.py`, in different functions.
Whichever merges second may need a small rebase. The new step-free test patches
`planner._blocked_stations` to return `(set(), True)`. If CL-12 changes that return shape, update the patch.

**Issues are disabled** on the repo, so the claim and progress for CL-06 are on PR #5, not on an issue.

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
