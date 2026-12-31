# CL-72: are the options the planner shows worth showing?

ChatGPT's sprint on #3 (8177016504), Account 1 item 3: look for poor alternatives and needless changes, classify
them, and fix only the real defects. This folder is the check and its results. It changes no app code.

```
python docs/cl72-route-quality/check.py docs/cl72-route-quality/route-quality.csv    # repository root, offline, ~50 s
```

## Method

- **Sample, seeded:** 100 audit journeys (each of the 25 ordered borough pairs at Wed 08:15, Wed 13:00, Wed 23:40 and
  Sat 17:45, random stations) and 25 held-out journeys with their own seed (one per borough pair, at one of the same four times, picked by that seed).
  2017 test timetable, buses left out (`avoid=("bus",)`; buses are CL-73). Same CSV on every run.
- **Every option shown** by `planner.plan_timed` is checked two ways:
  1. **Against the other options shown:** *dominated* if another option leaves no earlier, arrives at least a minute
     earlier, and has no more rides, no more walking (metres) and no higher fare.
  2. **Against an independent search** written for this check: a connection scan, round by round, giving the earliest
     arrival with at most 1, 2, 3 and 4 rides. It shares only the planner's inputs (trains, walking links, change
     times), not `router.raptor` or `planner._choose`. Like a one-fare trip, it changes trains only inside the fare
     gates, except a street walk to the Staten Island Ferry, which has no fare. It may walk the street to another
     station at the very start or the very end ("next door").
     - *extra change:* the search gets there no more than a minute later with fewer rides;
     - *missing:* the search has a trip with k rides at least 5 minutes earlier than anything shown with k rides or
       fewer, arriving within 10 minutes of the quickest option, and walking at most 5 minutes more.
  3. Also listed: options walking more than 1 km, and rides that pass the same stations twice (back-tracking).
- The **next_door** column says where the search's better trip starts or ends at another station than the one asked
  for. That is QA3-11's known gap (#241: `plan_timed` tries `_nearby_starts` only when its first search finds
  nothing), so those rows are counted apart.

## Results (`main` `f6e69a6`)

| | Audit (100 journeys, 160 options) | Held-out (25 journeys, 38 options) |
|---|---|---|
| Options with no finding | 140 | 35 |
| Dominated by another option shown | 2 | 1 |
| Extra change (fewer rides just as quick exists) | 18, **all** via a station next door | 3, all next door |
| Missing quicker trip | 9: 8 next door, **1 not** | 2, both next door |
| Long walk (> 1 km) | 1 | 0 |
| Back-tracking | 0 | 0 |
| Journeys touched by a next-door finding | 16 | 3 |

From the rider's own station, the planner never added an extra change, and missed a quicker trip only once: Bronx
Park East → Stapleton, which is BUG-99 below. The real defects are three, in order of rider cost:

### 1. A street walk to the Staten Island Ferry is charged as a second fare (BUG-99)

In the sample this is one journey (Bronx Park East → Stapleton). The other rows below were picked by hand to show
the pattern; how many trips it affects hasn't been measured.

`router.raptor` adds `STREET_WALK_TOLL_SECONDS` (20 min) to every street walk between rides, because walking out and in
again means paying again. The ferry has no fare, so walking from Bowling Green to Whitehall Terminal costs nothing,
yet the toll makes the search prefer a later boat reached through the passage from Whitehall St (R/W).

| Trip (2017 timetable, buses off) | Shown now | With no toll on that walk |
|---|---|---|
| Bronx Park East → Stapleton, Wed 13:00 (audit sample) | 15:06, 2 > W, 14:30 boat, $3 | **14:41**, 2 > 5 to Bowling Green, 14:00 boat, $3 |
| Parsons Blvd → Jefferson Av, Wed 13:00 | 15:17 | 14:52 * |
| 21 St-Queensbridge → Huguenot, Sat 17:45 | 20:07 | 19:37 * |
| Stapleton → Bronx Park East, Wed 13:00 (reverse) | 14:55 / 15:03 | unchanged |

\* Setting the toll to 0 everywhere (the experiment) also frees other street walks, so these two rows show the
size of the effect, not the fixed answer. The fare is $3 in every row.

**Why it isn't a one-line fix:** the ferry terminal shares id `330` with the 1 train's South Ferry station
(`ferry.WHITEHALL`). Dropping the toll on walks into `330` would also make "4 to Bowling Green, walk, 1 at South Ferry"
look free to the search, though it costs a second fare. The fix needs the ferry's boarding point at Whitehall to be a
stop of its own in the search graph, with the walk to it untolled. That's in `transit._graph` / `planner.py`, which
#270 and #273 are changing, so it waits for the safety release (proposed CL-75). The typical-times planner has a
similar toll (`transit.OUT_OF_SYSTEM_PENALTY_MIN`), but it isn't the problem there: for Bronx Park East → Stapleton it
offers "5, ferry, SIR" (100 min) with or without the toll.

### 2. A slower trip that pays twice is kept beside a one-fare trip (BUG-100)

Two causes in `planner._choose`:

- **`beats()` ignores the fare and counts changing inside a station as walking.** Bedford Park Blvd → 8 St-NYU, Wed
  23:40: "D, walk Broadway-Lafayette → Prince St, N" ($6, 00:32:30) is shown beside "D, Q" ($3, 00:31:30). Same
  departure, same rides, a minute later and $3 dearer, but its 156 s of street walk is less than the 180 s change at
  34 St-Herald Sq, so neither "beats" the other. Same pattern: Old Town → 21 St, Wed 13:00 (R > walk > G, 7.5 min
  slower).
- **The "different line from the start" rule picks from every trip without a pointless change**, including ones another
  trip beats on every count, and doesn't put one fare first (the bus-led rule below it does). DeKalb Av → Jackson Av,
  Sat 17:45: "R, walk Atlantic Av → Bergen St, 2" ($6, 18:41) is added as the backup to "Q, 2" ($3, 18:29).

Fix (proposed, `planner.py`, after the safety release): in `beats()`, compare street re-entries, and let walking that
differs by under a minute not count; in the different-line rule, sort by re-entries first, as the bus-led rule does.

### 3. A station next door is quicker (QA3-11, BUG-101)

16 of the 100 audit journeys and 3 of the 25 held-out ones have a quicker or simpler trip from or to a station a short
walk away, e.g. 34 St-Penn Station → Parkside Av, Sat 17:45: 46 min with a change, against 30 min by the Q from
34 St-Herald Sq (4.4 min walk); WTC → 33 St: the 6 from Brooklyn Bridge in one ride. QA3-11 (#241) has the failing
tests and the likely cause. This check sizes it: it is the biggest single source of poorer options, though most
gains are under 10 minutes. It is CL-71's neighbour in `planner.py` and waits for the same release.

### Not a defect

- The long walk (Beach 25 St → 3 Av-138 St, 23:40, 1,030 m between the A at Lafayette Av and the 4 at Bergen St) is
  the only option shown at that hour, and the search finds nothing quicker with one fare.
- 53 of the 100 audit journeys show one option. With buses off and the slowness limit, that is expected; it is not a
  finding here.

## Limits

- The search shares the planner's timetable, walking links and change times, so it can't find mistakes in them.
- No buses, railroads, NYC Ferry, live times or addresses. Railroad options are compared with the other options shown,
  not with the search.
- Fares aren't checked against the tariff here (CL-74). One question for CL-74: Old Town → 21 St by the SIR, the ferry
  and the subway costs $6 in both options shown.
- 2017 timetable only. The arrive-by and step-free planners aren't covered.

## Files

- `check.py`: the check.
- `route-quality.csv`: one row per option shown (and per missing trip), with its finding.
