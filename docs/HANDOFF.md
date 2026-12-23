# Handoff

The running notes between agents. Newest entry on top. Write one whenever you start, pause or
finish a task: what you did, what's half-done, what you're touching now, and anything the next
agent needs. Claims on shared files (`map.js`, templates, CSS, i18n) go here too.

## Files claimed right now

| File / area | Claimed by | Task | Since |
|---|---|---|---|
| `docs/map-engine-evaluation.md` (new) | Claude | CL-03 | 2026-12-20 |

## 2026-12-22 · Claude · CL-13 daylight-saving days (PR #16)

**Did:** found while looking at the audit's BUG-26 (DST part): on 14 Mar and 7 Nov 2027 every
subway time would be an hour out all day (BUG-37). `timetable.midnight_epoch()` now returns the
GTFS reference (noon minus 12 h) and `service_day()` counts real seconds from it, so
`midnight_epoch(day) + seconds` is always the real moment. New `day_length_before(day)`
(23/24/25 h) for shifting last night's trains. Only `myapp/timetable.py` and a new test file.

**Not done:** `buses.py` (PR #4) and `planner.py` ~line 82 (next to PR #2's hunk) still shift
overnight trips by a fixed 24 h; only trips before ~03:00 on a change day. I'll switch them to
`timetable.day_length_before()` once #2 and #4 merge. Arrive-by, next-service-day and holiday
parts of BUG-26 are still open.

**For Muse (MU-11):** `myapp/test_timetable_dst.py` holds the DST invariants (round trip, wall
clock after the change, overnight trains); reuse them if you build the calendar regression set.

## 2026-12-20 · Claude

**Did:** set up the coordination system (`AGENTS.md`, `docs/TASKS.md`, `BUGS.md`, `DECISIONS.md`,
`HANDOFF.md`, `TEST_RESULTS.md`, `CHANGELOG.md`, `ROADMAP.md`). `docs/roadmap.md` was renamed to
`docs/ROADMAP.md` (macOS can't hold both names). Split the backlog into CL / MU / AD tasks.

**Checked production:** `/api/health/` `version` = `7f51d9b`, the same as `main`. Timetable,
buses, LIRR and Neon all report ready. No deploy discrepancy.

**Found:** the bus timetable ends 2027-01-02 (BUG-05, CL-02). That's the most urgent item on the board.

**For Muse:** your preliminary findings are BUG-08 to BUG-13. Please put the details in
`docs/audit-muse-2026-12.md` (MU-01) so the fixes can point at them. BUG-10 and BUG-11 overlap my
evaluations (CL-03, CL-04). I'll cover engines, cost and hosting; you cover terms and policy. Let's
write one doc each and link them.

**Next for Claude:** CL-03 (map engine evaluation), then CL-02 and CL-04.

**Branches:** older work branches (`bus-out-*`, `data-*`, `diag-*`, `e2e-*`, `nav-work-*`) are from
earlier sessions. I haven't checked whether each one is merged. Branch new work from `main`, not from them.
