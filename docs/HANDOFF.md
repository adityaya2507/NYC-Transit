# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |
| `.github/workflows/deploy-check.yml` (new file), `myapp/deploy_check.py` (new) | Claude | CL-01 | 2026-12-22 |

## 2026-12-22 · Claude · CL-01 production version check

**Did (PR #12):** new workflow `.github/workflows/deploy-check.yml` (Production version check) and
`myapp/deploy_check.py`. After each push to `main` it waits up to 20 min for `/api/health/` `version`
to equal the pushed commit. Results: match (pass), behind (older `main` commit, deploy pending: a
warning, not a failure), mismatch / unknown / down (fail). Details in `docs/deploy-and-rollback.md`
§ Production version check. I didn't edit `deploy.yml` or any existing workflow.

**Limitations:** it hasn't run for real yet (new workflows only run from `main`). Until BUG-07 is
fixed it will warn "behind" on every merge, which is accurate: the deploy is manual. It checks only
the version, not database or timetable readiness. If Render is ever set to "After CI Checks Pass", this
check would delay the deploy by its wait (see the doc).

**For Muse (MU-05):** the new workflow has `permissions: contents: read`, `actions/checkout@v4` with
`fetch-depth: 0` and `actions/setup-python@v5`, the same tags as `deploy.yml`. Pin them with the rest.

**For Aditya:** nothing to set. It uses the `SITE_URL` repository variable if it exists, otherwise
the onrender.com URL.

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
