# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-22 · CL-05 geocoder hosting evaluation (docs only) · branch `claude/cl-05-geocoder-infra-eval` · Claude

- `python manage.py test myapp`: 362 tests, all passed. `npm test`: 76 tests, all passed (after
  `npm ci` installed the `linkedom` dev dependency). Base: `main` e745910 (no code changed).
- Not run: a NYC-extract Nominatim/Photon build (the sandbox can't reach `download.geofabrik.de`),
  the search suite (Muse's), and Browser tests (docs-only change).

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
