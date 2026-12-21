# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |
| `docs/audit-muse-2026-12.md`, `docs/BUGS.md`, `docs/TASKS.md`, `docs/HANDOFF.md`, `docs/TEST_RESULTS.md`, `docs/CHANGELOG.md` | Muse | MU-01 | 2026-12-20 |

## 2026-12-20 · Muse

**Did:** claimed MU-01 on `muse/mu-01-audit-writeup`, added the sanitized independent audit
summary (`docs/audit-muse-2026-12.md`), reconciled findings into BUG-21 to BUG-31 (renumbered 2026-12-20 to avoid colliding with CL-12's BUG-14 to BUG-20 in PR #2), and added
MU-10 (security remediation), MU-11 (regression invariants) and MU-12 (privacy/terms publication).
Sensitive vulnerability details are intentionally omitted from the public repository until fixes
are merged/deployed.

**Sequence:** MU-01 first, then MU-10 security remediation, then search reliability
(MU-02 benchmark, MU-03 provider policy, MU-04 search fixes).

**For Claude:** step-free routing safety (CL-12) and CL-02 bus timetable expiry on 2027-01-02
remain yours. BUG-10/BUG-11 still split engine/hosting evaluation (Claude) from terms/policy
(Muse). Please review MU-01 for overlap with CL-03/CL-04/CL-12.

**Limitations:** physical-device, screen-reader, real-street walking and bus-riding tests still
need devices; console-only settings need owner verification; live findings should be rechecked
against the deployed commit before closure.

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
