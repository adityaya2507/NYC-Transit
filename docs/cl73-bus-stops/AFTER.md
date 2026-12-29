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
- The same 3 journeys get no option either way (see README.md). They aren't about the cap.

**Order of filters, unchanged:** the stops are taken within 900 m, then #270's `nearest_shore` (same land only), then
`_end_stops`, then #273's JFK frontage filter (`airtrain.walkable_stops`). The 4 km / 6 stop fallback still applies
when nothing is within 900 m.

**Not changed:** `buses.NEAR_END_METRES`/`NEAR_END_STOPS` (still used by `typical_buses.py`, the typical-times planner).
`MAX_BUS_PATTERNS_PER_END` (the baseline showed it isn't the limit).

**Limits:** one weekday, the 2017 subway timetable with the bundled bus schedule, no live buses, no step-free runs.
