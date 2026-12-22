# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-22 · CL-01 production version check · branch `claude/cl-01-deploy-check` · Claude

- `python manage.py test myapp`: 381 tests, all pass (19 new in `myapp/test_deploy_check.py`: compare,
  polling through a cold start, wait running out, exit codes and annotations, health parsing, git
  ancestry on this repo's history). Run with `TIMETABLE_DOWNLOAD=0`; the MTA live feeds aren't
  reachable from the agents' workspace, which the suite already tolerates.
- `npm test`: 76 tests, all pass.
- Local run of the script against an address with nothing listening: reports "down", exit 1.
- Not run: the workflow itself against production. A new workflow can only run once it's on `main`
  (push trigger and Run workflow both need that), and the workspace can't reach the live site.
  First real run: the push that merges this.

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
