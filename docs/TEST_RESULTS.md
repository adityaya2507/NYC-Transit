# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-21 · CL-12 Muse follow-up · branch claude/cl-12-step-free-safety · Claude

- Test-only change: `myapp/test_phase2.py` (Jay St step-free journey) now asserts the label matches
  the grade exactly: `verified` has "step_free" and not "step_free_unverified", `unverified` the
  reverse (Muse's suggestion on PR #2).
- `python manage.py test myapp`: 408 tests, OK. `npm test`: 79/79 pass (after `npm install` for
  linkedom; without it 2 files fail to load). Browser tests not re-run: no app code changed.
  The live MTA feeds can't be reached from the agent sandbox (pre-existing; those tests get no data).

## 2026-12-20 · CL-12 step-free safety · branch claude/cl-12-step-free-safety · Claude

- Baseline on `main` e745910: `python manage.py test myapp`: 362 tests, OK. `npm test`: 76/76 pass.
- On the branch (99b8169): `python manage.py test myapp`: 392 tests, OK (30 new in
  `myapp/test_step_free_safety.py`). `npm test`: 76/76 pass.
- Mutation check: removing the outage filter for address starts/ends makes 2 of the new tests fail.
- GitHub Actions on 1da67cf: "CI and Deploy" success, "Browser tests" (Playwright + Lighthouse,
  local server) success: https://github.com/adityaya2507/NYC-Transit/actions/runs/50690746384
- The live MTA
  elevator feed can't be reached from the agent sandbox, so outage-name matching was tested on
  sample outages only. Some older tests try the feed and quietly get no data (pre-existing).
- After the PR #2 review (step-free grades): `python manage.py test myapp`: 408 tests, OK
  (16 new in `myapp/test_step_free_safety.py`: grade unit tests, end-to-end `/api/trip/` on both
  planners for feed down, unmatched outage, chosen blocked end, chosen inaccessible start, unknown
  entrance, no options). `npm test`: 79/79 pass (3 new in `trip.test.mjs` for the rider-facing
  notes; the i18n test checks the new strings in all six languages). Mutation check: making
  `grade()` ignore unknown outages and entrances fails 7 tests. Skipped: Playwright/Lighthouse
  locally (run the "Browser tests" workflow on the new head; it's a manual workflow).

## 2026-12-20 · production check · 7f51d9b · Claude

- `/api/health/` on production: ok, `version` 7f51d9b (= `main`), timetable ready (5,598 patterns),
  buses ready (9,319 patterns, covers 2026-10-08 → 2027-01-02), LIRR ready (858 patterns), Neon ok
  (96 ms), no CSP reports.
- Cold start: home page 26.9 s after idle (BUG-06).
- No code changed, so the suites weren't re-run.

## 2026-12-10 · Session B release · 355b010 / 7f51d9b

From `docs/final-report-2.0.md` § Test results: both GitHub workflows ("CI and Deploy", "Browser
tests") passed on each `nav-work-N` branch before `main` was fast-forwarded. Search suite (157
queries) not re-run on production. Last run (Session A): 87% first hit, 93% top five.
