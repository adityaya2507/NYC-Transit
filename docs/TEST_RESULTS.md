# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

## 2026-12-21 · CL-03 (docs only) · branch `claude/cl-03-map-engine-eval` · Claude

- `python manage.py test myapp`: **362 OK** (main's suite; no code changed).
- `npm test`: **76/76 pass**.
- Lighthouse 12.3.0 (mobile, simulated slow 4G), local gunicorn with tiles, fonts and MTA feeds
  blocked by the sandbox: `/map/` perf 61, LCP 4.4 s, TBT 480 ms, 311 KB; `/plan/` 63, 4.4 s,
  510 ms, 313 KB. CI Browser tests run 50860951289 (with real tiles): `/map/` 50, `/plan/` 48.
- Not run: Browser tests on this branch (docs only); MapLibre options (no tile host reachable).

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
