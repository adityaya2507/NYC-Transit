# Test results

One entry per test run that matters: before a PR, after a merge, after a deploy. Newest on top.
Say what ran, on which commit, pass/fail counts, and anything skipped and why.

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
