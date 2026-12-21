# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-20 · MU-01 audit evidence · 7f51d9b application baseline · Muse

- Isolated disposable-copy test run with temporary SQLite, dummy credentials, mocked/disabled
  external services and networking disabled during test execution.
- Django system check: passed. Migration drift check: no changes detected. Temporary SQLite
  migrations: passed. Static collection: passed.
- Django tests: **362 passed**. Node tests: **76 passed**.
- MU-01 itself is documentation-only; no application code changed. GitHub CI on the PR is the
  merge gate for the documentation branch.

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
