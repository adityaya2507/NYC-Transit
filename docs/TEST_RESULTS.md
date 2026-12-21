# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-21 · CL-08 branch (`claude/cl-08-render-auto-deploy`) · Claude

- Docs-only change (no code). `python manage.py test myapp`: 362 tests, OK.
  `npm test`: 76/76 pass, after `npm ci`. Without `node_modules`, 2 files
  (`components.test.mjs`, `i18n-render.test.mjs`) fail to load. That's the environment, not the code.
- MTA feed requests were refused by the workspace network during the Django run. The tests don't
  depend on them.
- Not run: Browser tests (no code changed), search suite (Muse's area), and any check on production
  or the Render dashboard (the workspace can't reach either).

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
