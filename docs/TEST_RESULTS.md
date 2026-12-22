# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-22 · CL-09 Metro-North stage 1 · 309df94 · Claude

- `python manage.py test myapp`: 373 tests, all pass (11 new in `test_mnr.py`). Live MTA feeds
  are unreachable from the sandbox; the suite handles that as before.
- `npm test`: 76 tests, all pass (after `npm ci` installed `linkedom`; without it 2 files fail to import).
- Real-feed build, workflow "Build Metro-North data" run 51127288539: success. 6 lines, 112
  stations (94 step-free), 889 timetable patterns, 23,772 trips, dates 20261217–20270523. Every
  line's patterns start at Grand Central or a branch junction (Stamford, Bridgeport, Croton-Harmon).
- Not run: Browser tests (no page changed), search suite (search untouched).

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
