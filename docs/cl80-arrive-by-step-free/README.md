# CL-80: arrive-by and step-free options, checked like CL-72

CL-72 (`docs/cl72-route-quality`) checked ordinary "leave at" trips and listed as a limit: "the arrive-by and step-free
planners aren't covered". This folder covers them. It changes no app code.

```
python docs/cl80-arrive-by-step-free/check.py docs/cl80-arrive-by-step-free/arrive-by-step-free.csv   # repository root, offline, ~4.5 min
```

## Method

Same seeded journeys as CL-72 (100 audit, 25 held-out; 2017 test timetable, buses off, `live=False`, downloads off),
plus 25 after-midnight arrive-by journeys (deadline Thu 00:20, own seed). Each journey is planned three more ways:

| Mode | Planner call | Independent search (written for this check; shares only trains, walking links, change times and `transit.is_step_free`) |
|---|---|---|
| arrive-by | `plan_timed(arrive_by=T)` | **Reverse** connection scan: the latest departure that still arrives by T, with at most 1, 2, 3, 4 rides. Same fare rule as CL-72 (no street walk between rides, except to the Staten Island Ferry) |
| step-free | `plan_timed(step_free=True, depart=T)` | CL-72's forward scan, boarding and getting off only at step-free stations (or the trip's own ends), walks between rides only between two of them, the planner's step-free change time (+120 s, also on walks between rides) |
| outage | as step-free, with the elevator out at one station of the quickest step-free option (seeded pick, never an end) | the step-free scan without that station |

Findings: **late** (arrives after the deadline, without `arrive_by_missed`); **missing** (a trip with k rides leaves at
least 5 min later, or for leave-at arrives 5 min sooner, than anything shown with k rides or fewer, within 10 min of
the best shown, walking at most 5 min more); **extra change**; **dominated** (arrive-by: another option leaves at least
a minute later, arrives no later, with no more rides, walking or fare); **not step-free** (an option boards, gets off or
changes at a station that isn't step-free); **uses outage**. *next door* marks trips the search starts or ends at
another station a short walk away (CL-79's subject), counted apart.

The two searches were checked against each other on 30 journeys: CL-80's forward scan gives CL-72's arrivals exactly,
every reverse departure, searched forward, arrives by the deadline, and none leaving 2 min later does (96 of 96).

## Results

On `main` `e8d8bf4` (`arrive-by-step-free.csv`) and on the integration queue merged locally in Account 2's order
(#266, #285, #288, #290, #289, #286, #292, #293 on `e8d8bf4`; `arrive-by-step-free-queue.csv`). Each cell is main / queue. "Missing" rows count distinct **journeys** (one
per journey however many ride counts it misses); every other row counts **options** with that finding:

| | Arrive-by, audit (100) | held-out (25) | after midnight (25) | Step-free, audit (100) | held-out (25) | Outage, audit (88) | held-out (22) |
|---|---|---|---|---|---|---|---|
| Late | 0 / 0 | 0 / 0 | 0 / 0 | | | | |
| Not step-free | | | | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Uses the outage station | | | | | | 0 / 0 | 0 / 0 |
| Missing, from the rider's own station | 8 / **5** | 1 / **1** | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| Missing, next door | 10 / 8 | 1 / 0 | 3 / 1 | 4 / 1 | 0 / 0 | 5 / 5 | 0 / 0 |
| Dominated | 12 / **13** | 3 / 1 | 1 / 3 | 2 / 2 | 0 / 0 | 1 / 1 | 0 / 0 |
| Extra change (all but one next door) | 19 / 14 | 4 / 4 | 6 / 2 | 11 / 12 | 0 / 1 | 14 / 11 | 0 / 0 |

No trip at all, by either search: 1 step-free journey on both; outage 26 + 4 journeys on main, 24 + 4 on the queue (the
station picked was the only step-free way).

**The outage columns are not paired.** `outage_pick` samples a station from each revision's own quickest step-free
option, so the closed station differs on 6 of the 110 outage journeys between the two runs (Codex on #294). The two
"recoveries" from no trip (321 → 512 Sat 17:45, 457 → 512 Wed 23:40) closed a different station on the queue (465 and
402 instead of 501), so they are different scenarios, not fixes. Compare outage counts between revisions only after
freezing the outage ids.

**Step-free is clean.** No option boards, gets off or changes at a station that isn't step-free, none uses the
station whose elevator is out, and from the rider's own station the planner never misses a quicker step-free trip.
(A first run without the +120 s on walks between rides showed 11 "missing" trips: all were that rule, not a defect.)

**Arrive-by has one real defect, BUG-107, with two faces.** The base search finds the latest departure; every other
search (other line, next door, fewer changes) then runs from that departure and finds the *earliest arrival* after it.

1. **A trip with fewer changes that must leave a little earlier is never found.** It arrives late from the base
   departure, so `search()` drops it (it retries only when every trip it found is late). Gun Hill Rd -> Queensboro
   Plaza by 13:00 Wed: shown only 2 > 5 > W, 3 rides, leave 12:00:30; the 2 to Times Sq and the 7, 2 rides, leaves
   11:52:30. Same pattern: 39 Av -> Allerton Av, Ralph Av -> Northern Blvd, St Lawrence Av -> Far Rockaway, 103 St-Corona
   Plaza -> Annadale, 40 St -> Far Rockaway (held-out). CL-72's leave-at check found no such case from the rider's own station.
2. **Alternatives leave earlier than they need to.** 34 St-Penn Station -> Parkside Av by 17:45 Sat: the Q from Herald
   Sq is shown leaving 17:05:36 to arrive 17:35, though the 17:11:36 Q still arrives by 17:45. Fulton St -> 34 St-Hudson Yards
   by 23:40: the 5 > 7 backup leaves 5 min before the 2 > 7, arriving no later. Most "dominated" rows are this: an
   alternative pinned to the base trip's departure, not to the deadline.

A smaller one, not filed separately: in arrive-by, CL-77's dearer-twin rule (#286) keeps a $6 trip that leaves with a
$3 one and arrives a minute sooner (57 St -> Columbus Circle by 08:15: F > C for $6, F > D for $3, both leave 07:59:30),
because arriving sooner is counted as a gain. Once BUG-107's fix pins every option to the deadline, this mostly goes;
re-run this check then.

The next-door rows are CL-79's subject (#293): leave-at it now offers them; in arrive-by the next-door trip is found
but has the same early-departure problem (face 2).

Fix: CL-81 (separate PR), in `planner.py`/`router.py`: every on-time trip is moved to the latest trains that still make
the deadline (the last ride first, then CL-37's `_leave_late` back through the connections), and a late trip with fewer
rides than every on-time one is searched again from earlier, up to three times (`ARRIVE_BY_RETRIES`), at most 15 min
back.

## Limits

- The searches share the planner's timetable, walking links, change times and step-free station list, so mistakes in
  those can't show here (CL-35 audits the step-free data).
- No buses, railroads, NYC Ferry, live times or addresses (as CL-72). Outages are one station at a time, offline
  (`planner._blocked_stations` patched), not the live elevator feed.
- The queue results come from a local merge of PRs not yet on `main`; they move when those PRs change.
- 2017 timetable only.

## Files

- `check.py`: the check (imports CL-72's helpers from `docs/cl72-route-quality/check.py`).
- `arrive-by-step-free.csv`: one row per option shown (and per missing trip) on `main` `e8d8bf4`.
- `arrive-by-step-free-queue.csv`: the same on the local integration of the queue.
