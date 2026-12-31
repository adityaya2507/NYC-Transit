# CL-92: overnight trips, checked like CL-72

CL-72 (`docs/cl72-route-quality`) checked "leave at" trips at Wed 08:15, 13:00, 23:40 and Sat 17:45. CL-80 added
after-midnight **arrive-by** trips. This folder covers **leaving between 01:30 and 04:40**, when the subway runs its
overnight pattern (locals on the express tracks, no B, C, W or Z, the Rockaway shuttles) and the Staten Island Ferry
runs hourly. It changes no app code.

```
python docs/cl92-overnight/check.py docs/cl92-overnight/overnight.csv     # repository root, offline, ~45 s
```

## Method

CL-72's `check.py`, unchanged (same independent connection scan, findings and thresholds), with only its times and
seeds replaced (`check.py` here loads it and swaps them):

- Times (2017 test timetable): **Wed 01:30** (Tuesday night), **Thu 03:30**, **Sat 02:15** (Friday night),
  **Sun 04:40** (Saturday night, before the Sunday pattern). Buses off, `live=False`, downloads off.
- 100 audit journeys (4 per ordered borough pair, seed 20261231) and 25 held-out (seed 20261232). One audit journey
  produced no row (no trip shown and nothing the search counts), so 99 are listed.

Three trees, same sample:

| Run | Tree | CSV |
|---|---|---|
| main | `main` `c295399` | `overnight.csv` |
| queue | the routing queue's head, #317 `c749326` (#309 → #296 → #293 → #298 → #286 → #300 → #314 … #317 on `main`) | `overnight-queue.csv` |
| queue + #281 | the same with #281's `fares.py` (CL-74, BUG-102) applied | `overnight-queue-281.csv` |

## Results

| | main | queue | queue + #281 |
|---|---|---|---|
| Options shown (audit / held-out) | 134 / 35 | 137 / 37 | 135 / 37 |
| Back-tracking | **2** | 0 | 0 |
| Dominated (both are the different-line backup, below) | 2 | 2 | 2 |
| Missing, from the rider's own station | 0 | 0 | 0 |
| Missing, next door (QA3-11) | 3 / 2 | 0 / 2 | 0 / 2 |
| Extra change (all next door) | 6 / 1 | 6 / 1 | 6 / 1 |
| Long walk, no trip (both) | 0 | 0 | 0 |

**From the rider's own station the planner misses no quicker overnight trip, on any of the three trees**, by CL-72's
test: a trip with at most four rides arriving at least 5 min sooner than anything shown with as few rides, within
10 min of the quickest shown, walking at most 5 min more.

### main → queue: 15 of 124 journeys change (13 in the options shown, 2 in their order only)

Measured per journey: the quickest arrival shown is the same on 123 and 26 min instead of 37 on 1 (Bowery → 96 St);
the cheapest fare shown is the same on 119 and $3 instead of $6 on 5. Neither is worse on any journey.

The two order-only changes (Codex on #318) put a trip with one more ride first, at the same arrival and fare, with
less walking: 2 Av → Nostrand Av, Sat 02:15 (F > 4, 192 m, before the 4 from Bleecker St, 493 m; 50 min), and
28 St → Bay Terrace, Wed 01:30 (four rides, 128 m, before three rides, 570 m; 119 min).

The 13 set changes:

- **Back-tracking gone (CL-85, #300):** Prospect Av → Beverley Rd, Thu 03:30, "R to DeKalb Av, Q back through
  Atlantic Av" is dropped (the N > Q at Atlantic Av, same arrival, stays). Great Kills → Sheepshead Bay, Wed 01:30: the
  change moves from Prince St (riding the N past Canal St and the Q back) to Canal St, same arrival.
- **Change at the first shared station (CL-85):** Bowery → Allerton Av and Crescent St → 167 St change J → 2/4 at
  Chambers St / Canal St instead of riding on; Bowery → Allerton Av also drops a $6 option beside the same trip for $3
  (CL-77).
- **Next door (CL-79, #293):** Bowery → 96 St, Thu 03:30: **26 min by the 6 from Spring St** (one ride) instead of
  37 min with a change. WTC → E 143 St: the 6 from Brooklyn Bridge in one ride, same arrival.
- **Fewer rides:** Fordham Rd → 7 Av, Sat 02:15: the 4 to Grand Army Plaza in one ride, 5 min after the 2-ride trip.
- **A $3 option beside a $6 one (CL-87, #309):** five journeys (Oakwood Heights → Forest Av, Stapleton → 69 St,
  Buhre Av → 191 St, Aqueduct → Avenue M, Van Siclen Av → 104 St), each 20 min slower than the $6 trip. Pleasant
  Plains → 238 St drops a $6 copy of a $3 trip.

### BUG-102 is most of the overnight $6 fares from Staten Island

With #281's fare rule (SIR → subway is a free transfer wherever you board, NYCT tariff Appendix IV), **8 of the
124 journeys**, all from Staten Island, show $3 instead of $6 for at least one option, and two of CL-87's 20-min-slower
$3 options above (Stapleton → 69 St, Oakwood Heights → Forest Av) are no longer needed, because the quickest is $3
now. Overnight the ferry is hourly, so the SIR → ferry → subway trip is common, and the wrong $6 shows more often
than in the day sample. **#281 isn't in the integration queue.** On top of the queue it applies cleanly and
`python manage.py test myapp` passes (1463 OK, 8 skipped).

### Not a defect: the two dominated options

Both are the planner's "different line from the start" backup (`planner._choose`: "the one to take when that line is
delayed"), which may be a little slower by design:

- 2 Av → 23 St, Sat 02:15: the F at 02:20:30 (arrive 02:32:54, 346 m walk) and, as the backup, a 7.7 min walk to
  Bleecker St for the 4 (arrive 02:36:18, 768 m). Same fare, one ride each.
- Jay St-MetroTech → 52 St, Sun 04:40: F > 7 (05:34:30) and A > 7 through 42 St (05:36:30). Same departure and fare.

Whether a backup that also walks twice as far is worth showing at 2 am is a product question, not a routing error; I
haven't changed it.

## Limits

- Same as CL-72: the search shares the planner's timetable, walking links and change times; no buses, railroads,
  NYC Ferry, live times or addresses; 2017 timetable only.
- One sample of 124 journeys at four times. The overnight arrive-by cohort is CL-80's.
- The queue tree is #317's head; #308 (CL-86) isn't in it.

## Files

- `check.py`: loads CL-72's check and runs it at the night times.
- `overnight.csv`, `overnight-queue.csv`, `overnight-queue-281.csv`: one row per option shown (and per missing trip),
  with its finding, for the three trees.
