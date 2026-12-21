# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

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
