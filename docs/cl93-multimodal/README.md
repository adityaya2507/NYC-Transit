# CL-93: bus and subway trips, checked like CL-72

CL-72, CL-80, CL-83 and CL-92 plan from station to station with buses left out. This folder checks **door-to-door
trips with buses on**: from one street corner to another, as a rider who types two addresses gets them. It changes no
app code.

```
python docs/cl93-multimodal/check.py docs/cl93-multimodal/multimodal.csv     # repository root, offline, ~3 min
cd /path/to/other/tree && python /path/to/this/docs/cl93-multimodal/check.py out.csv   # another tree
```

## Method

- **Journeys:** 100 audit (4 per ordered borough pair, seed 20261233) and 25 held-out (seed 20261234). Each end is
  the position of a bus stop served in the bundled bus timetable, in that borough (by the nearest station), the two
  at least 1.5 km apart. `plan_timed(location=..., goal_point=..., live=False)`, buses, the SIR, the Staten Island
  Ferry and NYC Ferry on. Wed 16 Dec 2026 08:15, 13:00, 23:40 and Sat 19 Dec 17:45.
- **Timetables:** buses from `myapp/data/bus.json.gz` (8 Oct 2026 to 2 Jan 2027). The subway is the 2017 test
  timetable with its services' dates moved to cover 2026-27 (the weekday, Saturday and Sunday patterns are
  unchanged), so both run on the same days. They were never published together: this checks the planner's search
  and choice, not real December 2026 service.
- **Checks**, as CL-72: dominated by another option shown; an independent search (a round-by-round connection scan
  written for this check) for the earliest arrival with 1 to 5 rides, giving "missing" and "extra change"; long walks
  (over 2,000 m door to door, both ends walked) and back-tracking on the train rides.
- **The search is wider than the planner on purpose.** It starts from every station within 2 km of an end (the
  planner: the nearest 8) and every bus stop within 1 km, and takes every bus pattern stopping at any of them. The
  planner's own bus stops differ by tree (`main`: the nearest 12 within 650 m; the queue: CL-73's `_end_stops`, every
  route's nearest stop then the nearest others, up to 36 within 900 m, then the fallback and the JFK terminal filter).
  So the shortlist isn't recomputed here: each journey records what the tree's own `planner._bus_extras` handed to its
  search (the start and goal stops, and the bus patterns after its service windows and caps). Each "missing" and
  "extra change" says whether the search's trip uses a station or stop off that shortlist at the **start** or
  **end**, or a **bus** line and direction with no pattern among those passed. That is pattern eligibility, not line
  presence: a line can stop at a shortlisted stop and still be flagged, when only its other direction, or none of its
  patterns running then, was passed (Hillside Av/Little Neck Pkwy → Centre St/Broome St, Wed 23:40, on the queue:
  the Q46 stops at Union Tpke/252 St, but only direction 0 is passed and the search rides direction 1). A finding
  with none of these flags is one the planner could have found.
- **Express buses** cost a premium, so "missing" and "extra change" are judged against local buses only. A separate
  "express bus missing" is listed when an express bus gets there 5 min or more before every local-bus trip and
  nothing shown with as few rides comes within 5 min.
- Not modelled: fares (a street walk between two stations still isn't allowed mid-trip, as in CL-72), buses that
  stop near neither end, the LIRR, Metro-North and NYC Ferry (those options are compared with the other options only).

Two trees, same sample:

| Run | Tree | CSV |
|---|---|---|
| main | `main` `c295399` | `multimodal.csv` |
| queue | the routing queue's head, #317 `c749326` (#309 → #296 → #293 → #298 → #286 → #300 → #314 … #317) | `multimodal-queue.csv` |

## Results

| | main | queue |
|---|---|---|
| Options shown (audit / held-out) | 229 / 50 | 244 / 56 |
| ... of them using a bus | 156 / 36 | 185 / 44 |
| Missing, using only what the planner considers | 0 / **1** | 0 / **1** |
| Missing, off the planner's shortlist | 8 / 4 | 3 / 0 |
| Extra change (all off the shortlist) | 12 / 2 | 6 / 1 |
| Express bus missing | 2 / 1 (2 off the shortlist) | 1 / 1 (1 off the shortlist) |
| Dominated | 5 / 2 | 6 / 1 |
| Long walk (> 2 km) | 27 / 3 | 19 / 4 |
| Back-tracking | 0 | 0 |

**With buses on, the planner misses no trip 5 min or more quicker that it could have found, except one fewer-rides trip.** (BUG-112 is 4.2 min, under that threshold: it was found by comparing the two trees.) Everything
else the search finds better boards a bus line, or starts or ends at a station or stop, that the planner's shortlists
leave out. The queue (CL-73's route-aware bus stops, re-landed by #309) cuts those by 75%: 12 → 3 missing.

- **The one "missing" inside the shortlist** (both trees): Richmond Av/Eltingville Blvd → Jamaica Av/183 St, Wed
  13:00. S79-SBS > R > F in 3 rides arrives in 160.7 min; the planner shows only trips with 4 or 5 rides, the quickest
  in 155.7 min. A fewer-rides option 5 min slower (CL-72's "worth offering" is 10 min).
- **Express bus** (inside the shortlist, both trees): the same journey by SIM1C > 5 > 6 > E > Q110 in 149.0 min,
  6.7 min before the quickest shown. Below the express rule's saving, so by design.
- **Dominated:** listed in the CSVs; not each traced to the rule that added it. One looks like BUG-100's second
  half (a backup that pays twice) in a door-to-door trip, on both trees: West Farms Rd/Hoe Av → Linden Blvd/Emerald St, Wed 08:15,
  6 > A for $6, 97.5 min, 1,882 m walk, beside 2 > A for $3, 91.5 min, 1,414 m.

### main → queue: 58 of 125 journeys change

- **Quicker:** 23 journeys, by up to 36 min (Staten Island → Avenue K, Wed 23:40: S79-SBS > R > B41, 105.8 min, was
  142.0).
- **Cheaper:** 6 journeys get a $3 option where `main` had only $6 (Staten Island trips by S79-SBS or SIR + ferry).
- **Slower (BUG-112):** Amsterdam Av/W 161 St → Yellowstone Blvd/65 Av, Sat 17:45. `main` leads A > F > Q23 for $6
  in 65.8 min and also offers C > E > R for $3 in 72.0; the queue's quickest is 70.0 min (C > M5 > R or A > R) and its
  $3 option is the 76.8-min C > E. The cause is how #289's bus network meets RAPTOR's street-walk toll (below).
- **Dearer cheapest, by design:** Richmond Rd/Buel Av → Avenue K (Wed 23:40) loses a $3 trip 36 min slower than the
  new $6 one; Targee St → New Dorp Ln (Wed 23:40) loses a $0 SIR trip (2,042 m walk) 23 min slower than the new $3
  bus trip. Both are past the cheapest-fare slack (CL-87).

### BUG-112 bisection

The same journey on each queue head: `a2dae74` (#293) and `63a4b73` (#298), which predate #289, give `main`'s
answer. `596a6a5` (#309), `6fdf75b` (#296), `4b6b604` (#286) and every later head, which all contain #289's code,
give the queue's. With #289 the bus routes passed to RAPTOR grow from 66 (6 lines) to 183 (20 lines, Q23 still among
them), and the first search's 2-ride answer becomes A > E at 76.8 min instead of A > R at 70.0, its 3-ride answer
A > M5 > R at 70.0 instead of A > F > Q23 at 65.8. Raising `MAX_BUS_PATTERNS` and `MAX_BUS_PATTERNS_PER_END` to
2,000 doesn't change it.

**Cause (confirmed by experiment):** #289's route-aware stops add the M5 at Broadway/W 161 St, near the start. In RAPTOR's first search, the M5 alone, then a walk from Central Park South/6 Av, reaches 57 St-7 Av and 57 St (F). Bus walks carry no street-walk toll. Meanwhile the A to 59 St-Columbus Circle plus a street walk to those stations carries `STREET_WALK_TOLL_SECONDS` (1,200 s) in `best`. So the bus-walk label takes both stations, and the A > R and A > F > Q23 boardings from them are never scanned. Removing only the M5, or setting the toll to 0, brings back A > R 70.0 and A > F > Q23 65.8. The planner's answer, C > M5 > R, pays $6 too: a bus walk between two subway rides isn't one fare either. So the one-label-per-station bias drops a quicker trip in favour of one that costs the same.

## Limits

- One synthetic pairing of timetables (2017 subway, 2026 buses). Bus-subway timing at real transfer points may differ.
- Ends are bus-stop corners, so every end has a bus stop next to it; places far from any bus aren't sampled.
- The search doesn't price trips, so "missing" never weighs a second fare.
