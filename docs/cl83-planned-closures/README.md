# CL-83: trip options during planned work, checked like CL-72

CL-72 (`docs/cl72-route-quality`) checked ordinary trips and CL-80 checked arrive-by and step-free ones. This folder
checks trips during a planned suspension, with and without replacement shuttle buses (CL-28, CL-38). It changes no
app code.

```
python docs/cl83-planned-closures/check.py docs/cl83-planned-closures/planned-closures.csv   # repository root, offline, ~3.5 min
```

## Method

The journeys are CL-72's seeded ones: 100 audit and 25 held-out, on the 2017 test timetable, with buses off,
`live=False`, downloads off and every elevator working. For each journey:

1. **The closure.** From the quickest ordinary option, one subway ride is picked (seed `20270102`). On that line, a
   run of stations in a row that the ride passes is closed, never the trip's own ends. The target length is 2 to 5,
   capped by the stations the ride has between those ends, so the actual length is 1 to 5: 8 closures have 1 station
   (D at 7 Av, for example), 32 have 2, 32 have 3, 22 have 4 and 31 have 5. Every one of the 125 journeys got a
   closure. They cover 22 lines, the SIR included.
2. **Two variants.** "Closed": `plan_timed(suspensions={"segments": {line: stations}})`, as `planned.suspensions_at`
   hands over an alert with no shuttle. "Shuttle": the same stations also go in `suspensions["shuttles"]`, for an
   alert that says free shuttle buses run.
3. **The independent search.** This is CL-80's forward connection scan, at most 4 rides. The closed line's trains
   are split at the closed stations, so a ride can neither stop there nor cross the gap. In the shuttle variant, the
   buses `shuttles.shuttle_routes` lays on are added as connections. That input is shared, like the trains.

The findings are CL-72's (**missing**, **extra change**, **dominated**), plus three more:

- **Through closure**: a train ride of the closed line boards, gets off or passes a closed station. The planner allows
  this only when nothing else gets there (CL-28), so it's labelled "only way" when the search finds nothing either.
- **No trip**: the planner shows nothing but the search finds a way.
- **Shuttle slower**: the lead rides a shuttle bus, but the closed variant has a trip that keeps off the closure and
  arrives at least 5 min sooner.

## Results (on #294's base: `main` `e8d8bf4` plus docs)

| | Closed, audit (100) | held-out (25) | Shuttle, audit (100) | held-out (25) |
|---|---|---|---|---|
| Options shown | 165 | 41 | 166 | 46 |
| CL-80 forward checks OK (closure checks counted separately) | 144 | 36 | 144 | 41 |
| No finding in any check (distinct options) | 121 | 27 | 141 | 40 |
| Through closure while the 4-ride search finds another way | 0 | 0 | 0 | 0 |
| Through closure, the 4-ride search finds no way either | 23 | 9 | **3** | **1** (BUG-108) |
| No trip | 0 | 0 | 0 | 0 |
| Missing (rider's own station / next door) | 1 / 9 | 0 / 2 | 1 / 10 | 0 / 2 |
| Extra change (own / next door) | 1 / 17 | 0 / 5 | 1 / 16 | 0 / 5 |
| Dominated | 3 | 0 | 5 | 0 |
| Shuttle slower | | | 0 | 0 |

Shuttle buses appear in 67 options across 53 of the 125 journeys.

**Planned work doesn't make the options worse.** The rates match CL-72's ordinary run, which had 9 missing (8 of them
next door), 18 extra changes (all next door) and 2 dominated in the audit. The one own-station "missing" in both
variants is Bronx Park East → Stapleton, which is BUG-99, the ferry walk toll. It has nothing to do with the closure:
on #292 (CL-75), that trip is 101 min with or without the W closed. The next-door rows are CL-79's subject (#293). The
dominated rows are backup options, mostly the dearer twins CL-77 (#286) handles. Old Town → 21 St, for example,
shows a $6 R > G trip beside a quicker $3 5 > 7 one.

**No option rides a closed stretch when the 4-ride search finds another way**, in either variant. The search stops at
4 rides, so this doesn't cover longer ways round. BUG-108 is a case of that: a 6-ride shuttle way existed. In the closed
variant, the 32 trips through a closure are dead ends for that search: the A to the Rockaways, the SIR, the 7 to Hudson Yards, and the N in
Astoria at 23:40. The planner shows the suspended line there, as CL-28 intends, and the trip
carries the line's alert (`planned.affecting`, by route).

**"Shuttle slower" is 0** once trips through the closure are excluded. An earlier version of the check counted those
trips as the closed variant's best, which flagged 17 cases. Every one was a train that isn't running.

## BUG-108: with shuttle buses, a long trip can still ride the closed line

There are 4 cases, all SIR closures with the shuttle variant on: 116 St → Arthur Kill (Wed 23:40), Grasmere → Beach
60 St, Annadale → Cypress Av, and Clinton-Washington Avs → Great Kills. For example, 116 St → Arthur Kill with the SIR
closed from Stapleton to Old Town:

| | Shown |
|---|---|
| No closure | 2 > N > ferry > SIR St George-Arthur Kill, 155 min |
| SIR closed, shuttle buses run | **the same trip**, riding the SIR through the four closed stations |
| St George → Arthur Kill, same closure | SIR > shuttle bus Tompkinsville-Dongan Hills > SIR, 95 min (correct) |

The cause is in the router and the planner. `router.MAX_ROUNDS` is 5 rides, and the shuttle adds two: the shuttle bus
and the train again after it. 2 > N > ferry > SIR > shuttle > SIR is 6, so the search under the closure finds nothing.
`plan_timed` then falls back to "only a suspended line goes there" (`closed_stops={}`) and shows the closed stretch as
if it ran. Trips from Staten Island to the Bronx or Queens hit the same limit.

Rider effect: a train that isn't running is shown for part of the trip, with the line's alert beside it. Proposed fix
(CL-84): when shuttles are in play, retry the closure search with `max_rounds` raised by 2 before falling back to
ignoring the closure. My own search here stops at 4 rides, so it reports these 4 as "only way". The planner's
St George case above shows the shuttle way exists.

## Limits

- Buses are off (CL-73 covers them). With buses, some dead ends above may have a bus around the closure.
- One closure per journey, on the quickest trip's own line. A line-wide suspension (`lines`) and closures that
  include the rider's own station aren't covered.
- Shuttle times are the planner's estimate (`SHUTTLE_RIDE_FACTOR`, a bus every 10 minutes). The search uses the same
  estimate, so this checks the choice of trips, not the shuttle timings.
- Leave-at only. Arrive-by and step-free during planned work aren't covered here.
