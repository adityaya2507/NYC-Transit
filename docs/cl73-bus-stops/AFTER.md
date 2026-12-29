# CL-73 after: every route's nearest stop within 900 m, 36 in all

`compare.py` (read-only) runs #282's 110 seeded journeys three ways, on `release/safety-candidate` + CL-73:
2017 test timetable, the bundled bus schedule, Wed 12 Jul 2017 at 8:00, 12:00, 17:00 and 21:00, `live=False`.

| Stops at the place's end | Earlier by over 1 min | Median / max saved | Later by over 1 min | Lost its only option | No option | Median / p90 s per plan |
|---|---|---|---|---|---|---|
| before: nearest 12 within 650 m | — | — | — | — | 3 | 0.57 / 0.88 |
| nearest 36 within 900 m (#282's best) | 12 | 7.4 / 23.8 min | 0 | 0 | 3 | 0.57 / 0.94 |
| **CL-73: every route and direction's nearest within 900 m, then the nearest, 36 in all** | **14** | **7.0 / 31.0 min** | **0** | **0** | 3 | 0.55 / 0.95 |

- The two the route-aware rule adds over plain distance: a Staten Island place at (40.5949, -74.0739), 31 min sooner instead
  of 20, and a Canarsie place at (40.6328, -73.8992), where the B103 and B42 replace a 22.6 min walk to the L (6 min sooner).
- Planning time is within noise of before (one machine, one run each).

## Second pass (Codex on #289, 8196610538): the selector apart from the radius, and option quality

Same 110 journeys, re-run at the PR head (with the backup-line fix below). New columns: the lead option's fare and
rides, and the earliest trip for one fare ($3 or less).

| Variant | Earlier > 1 min | Median / max saved | Later | Lead dearer | Lead more rides | Earliest $3 trip later or lost | Median / p90 s |
|---|---|---|---|---|---|---|---|
| nearest 12, 650 m (before) | — | — | — | — | — | — | 0.59 / 0.92 |
| route-aware, 36, **650 m** | 7 | 6.5 / 21.9 | 0 | 2 | 1 | **0** | 0.58 / 0.95 |
| nearest 36, 900 m | 12 | 7.4 / 23.8 | 0 | 4 | 3 | **0** | 0.61 / 0.93 |
| **route-aware, 36, 900 m (this PR)** | **14** | **7.0 / 31.0** | 0 | 7 | 4 | **0** | 0.59 / 0.97 |

- The selector alone (650 m) gets half the gain; the radius the rest. In none of the 110 does the earliest $3 trip get
  later or vanish, under any variant.
- Of the 7 dearer leads at 900 m: 4 are express buses ($7.25 or $10.25) leading by 11-22 min, past
  `EXPRESS_MIN_SAVING_SECONDS`, as designed. 3 are $6 by a second bus-subway transfer that lead by only 2.3-3 min over
  a $3 trip still offered, each walking 390-560 m less. The 5-min second-fare lead rule counts only walks out along
  the street, not this. Filed as **BUG-105** (a product rule, not changed here).

## Clark St → Bellerose (the regression), fixed

The $3 A → Z → Q43 at 18:31 starts at High St, a short walk from Clark St, so it competes only for the one "different
line from the start" slot in `_choose`. That slot took the quickest of its pool, which at 900 m became A → Z → Q110
one stop → E two stops → Q43 at 18:26, $6 by its second bus-subway transfer. The slot now takes the cheapest first,
like the "another train after the bus" slot (CL-46) already did. The options are again those at 650 m: the $3 18:31
trip leads. `OneFareBackupLineTests` (2 tests) fail without it. None of the 110 journeys changes its earliest, lead or
earliest-$3 trip from this.
- The same 3 journeys get no option either way (see README.md). They aren't about the cap.

**Order of filters, unchanged:** the stops are taken within 900 m, then #270's `nearest_shore` (same land only), then
`_end_stops`, then #273's JFK frontage filter (`airtrain.walkable_stops`). The 4 km / 6 stop fallback still applies
when nothing is within 900 m.

**Not changed:** `buses.NEAR_END_METRES`/`NEAR_END_STOPS` (still used by `typical_buses.py`, the typical-times planner).
`MAX_BUS_PATTERNS_PER_END` (the baseline showed it isn't the limit).

**Limits:** one weekday, the 2017 subway timetable with the bundled bus schedule, no live buses, no step-free runs.
