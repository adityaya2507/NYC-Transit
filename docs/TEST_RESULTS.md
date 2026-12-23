# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-23 · CL-06 (PR #5) with `main` b74454a merged in · Claude

- `python manage.py test myapp`: **429 tests, all pass** (includes 8 in `myapp/test_trip_alternatives.py`,
  2 of them new for Muse's review: a walk start to a step-free nearby station is offered and graded,
  and it's never used when that station's elevator is out).
- `npm test`: **81 tests, all pass**.
- Mutation check: with `boardable` removed from the walk-start search and `drop_unsafe` disabled,
  2 step-free tests fail.
- Clark St → W 42nd on the merged code: still 2/3 and A/C at 08:30, 12:00 and 18:30.
  Jay St → Times Sq is the same as `main`.
- Not done: checking against the current MTA service. This workspace can't reach the MTA feeds or
  production (proxy 403), so the checks use the bundled 2017 timetable. Please check on the live site after deploy.

## 2026-12-23 · PR #10 with `main` 9d87a12 merged in · Claude

- `python manage.py test myapp`: 421 OK. `npm test`: 81 passed, 0 failed.
- Only shared docs conflicted, no code. The MTA live feeds can't be reached from this machine.

## 2026-12-23 · PR #4 with `main` 2e0c0d3 merged in (CL-12 + CL-02 together) · Claude

- `python manage.py test myapp`: 421 OK. `npm test`: 80 passed, 0 failed.
- Only shared docs conflicted; no code conflict. Independent review: Claude Account 2, approve
  (`docs/reconciliation-2026-12-23.md` on `claude/infra-backlog`).

## 2026-12-22 · CL-02 trip-card follow-up · branch `claude/cl-02-bus-feed-refresh` · Claude

- `python manage.py test myapp`: 370 tests OK. `npm test`: 77/77 (1 new: `busScheduleOutdated`).
- Rendered `optionCard` and `routeSummary` with an outdated Q43 leg in linkedom: the flag, the note and
  no contradictory "Scheduled times" line. `git merge-tree` with PR #2: code merges cleanly; only
  CHANGELOG/HANDOFF/TEST_RESULTS conflict, as before.
- Bus feed re-check `data-bus-5` (run 50965232134): succeeded; MTA bus feed still ends 2027-01-02.
- BUG-34 (stand-in day skips holidays): 375 Django tests OK (5 new in `StandInDayTests`). Mutation check:
  with the holiday skip removed, 2 of them fail. On the bundled data, Mon–Fri 4–8 Jan now borrow
  21–23 Dec and 17–18 Dec instead of the recess week and 31 Dec / 1 Jan.

## 2026-12-21 · CL-02 branch `claude/cl-02-bus-feed-refresh` · Claude

- `python manage.py test myapp`: 370 tests OK (8 new in `myapp/test_bus_feed.py`). The MTA live
  feeds can't be reached from the agent sandbox; the tests don't need them.
- `npm test`: 76/76 pass (no JS changed).
- Bus rebuild workflow on `main`'s code (`data-bus-3`, run 3): succeeded, 399 routes, 9,319 patterns,
  but the MTA feeds still end **2027-01-02**. Output `bus-out-3` not merged: same coverage.
- Edited workflow on this branch (`data-bus-4`, run 50737670460): succeeded. Read 12 days left, rebuilt,
  printed the expiry warning, compared end dates (bundled 20270102 = MTA 20270102). A push always
  publishes, so `bus-out-4` exists, with the same coverage. The scheduled-only path (skip when more than 45 days
  are left) can't be tested before merge: GitHub runs schedules on `main` only.
- CI and Deploy on cedd8a7: passed (Tests job; deploy skipped off main).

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

## 2026-12-21 · CL-06 (PR #5) · claude/cl-06-trip-alternatives · Claude

- `python manage.py test myapp`: **368 tests, all pass** (includes the 6 new ones in
  `myapp/test_trip_alternatives.py`).
- `npm test`: **76 tests, all pass**.
- The new tests fail on the old planner (3 failures, 1 error), so they catch BUG-01.
- An early version broke `test_phase2.test_brooklyn_to_midtown_weekday` (a walk-start trip pushed
  out A → 2). Fixed by keeping walk-start trips to the "other line" slot. Jay St → Times Sq now
  matches `main` exactly.
- Not run: Browser tests (Playwright + Lighthouse) and the search suite. No UI or search change.
  The workspace can't reach the MTA feeds or production.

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
