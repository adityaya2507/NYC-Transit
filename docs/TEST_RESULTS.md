# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-22 · CL-07 cold starts (docs only) · branch `claude/cl-07-cold-starts` · Claude

- `python manage.py test myapp`: 362 tests, all passed. `npm test`: 76 tests, all passed. Base: `main` e745910
  (no code changed).
- Push alerts workflow history (44 runs, 7–22 Dec): wake median 34 s, p90 41 s, max 94 s. Runs ~6.2 h
  apart instead of every 10 min. 7 failures (6 × HTTP 502, 1 × 120 s timeout). Details in `docs/cold-starts.md`.
- Local start-up (2 CPUs, gunicorn 1×8): app import 0.23 CPU-s / 45 MB, first health answer 0.34–1.2 s.
- Not run: a browser wake test on production (the host isn't reachable from the agent sandbox) and
  Browser tests (docs-only change).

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
