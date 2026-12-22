# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-21 · CL-04 walking router evaluation (PR, docs only) · branch `claude/cl-04-walk-router-eval` · Claude

- `python manage.py test myapp`: 362 tests, OK (on `main` + docs; the 408 on PR #2 include CL-12's new tests).
  Live MTA feeds unreachable from this sandbox; the suite doesn't depend on them.
- `npm test`: 76/76 pass (after `npm ci`; without it, 2 files fail only because `linkedom` isn't installed).
- Not run: the router build and golden-walk comparison in `docs/walking-router-evaluation.md`
  ("How to measure"). This sandbox can't reach Geofabrik or the FOSSGIS servers.
- Browser tests not run: no app code changed.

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
