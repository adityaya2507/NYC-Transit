# CL-73 baseline: the nearest-12 bus-stop cap at a trip's ends

ChatGPT's sprint item 4 on #3 (8177016504): "compare nearest-12 with sensible wider/route-aware candidates; at least
100 bus/multimodal journeys … measure latency and option quality". Read-only. Nothing in `planner.py` changes here:
the fix waits until the safety release frees it.

## Method
- **Journeys:** 110, seeded (`random.Random(73)`).
  - One end is a place 50–90 m from a real bus stop that is over 10 min on foot from the subway. These are the
    places where the planner adds buses.
  - The other end is a random subway station.
  - Half the journeys go each way, at 8:00, 12:00, 17:00 and 21:00 on Wed 12 Jul 2017.
- **Variants:** the timed planner (`plan_timed`, `live=False`) is run once per variant, patching only the cap
  constants. A variant is the end radius, the stops kept (`buses.NEAR_END_STOPS`) and the bus patterns per end
  (`planner.MAX_BUS_PATTERNS_PER_END`).
- **Measured:** the earliest arrival among the options, and the seconds per plan on this machine.
- **Files:** script `check.py`, rows `journeys.csv`.

**A first draft used the journey matrix's random place points instead.** There the cap almost never binds: the
median end had no bus stop within 650 m, and only 7 of 120 had more than 12. That's why the sample is now taken at
real bus stops.

## Results
At 96 of the 110 ends, more than 12 stops are within 650 m (median 23), so **today's cap binds at most places the
bus serves**.

| Variant | Journeys arriving > 1 min earlier | Median / max minutes saved | Later | Median / p90 s per plan |
|---|---|---|---|---|
| today: 650 m, 12 stops, 140 patterns | — | — | — | 0.92 / 1.75 |
| 650 m, 24 stops | 6 | 7.4 / 21.9 | 0 | 1.00 / 1.81 |
| 650 m, 36 stops | 7 | 6.5 / 21.9 | 0 | 0.97 / 1.63 |
| 900 m, 24 stops | 10 | 7.4 / 23.8 | 0 | 0.96 / 1.67 |
| 650 m, 12 stops, 280 patterns | 0 | — | 0 | 0.95 / 1.66 |
| **900 m, 36 stops, 280 patterns** | **12 (11%)** | **7.4 / 23.8** | **0** | 0.95 / 1.74 |

- **The pattern cap isn't the limit.** Doubling it alone changes nothing. The stop count and radius are what bind.
- **No journey got later, and none lost its only option.** Planning time is within noise, about ±0.1 s.
- **Biggest gains** are three Staten Island journeys to places near (40.613, -74.128), (40.595, -74.074) and
  (40.593, -74.133): 20–24 min earlier with a wider cap: the faster route most likely stops just past the 12th nearest stop (not traced leg by leg).
  Next are Queens and the Bronx: (40.722, -73.779), (40.699, -73.774) and (40.836, -73.819), 7–9 min.
- **3 journeys get no option in any variant.** They need their own look and are not about the cap:
  - to (40.842, -73.826), the Bronx
  - from (40.703, -73.962), Williamsburg
  - to (40.659, -73.756), Rosedale

## Recommendation (CL-73, after the safety release)
- Keep **one nearest stop per route and direction** within 900 m before taking the nearest stops by distance.
  That is route-aware, and doesn't let one busy corner of many stops crowd out a faster route a block away.
- Cap the total at 36.
- Leave `MAX_BUS_PATTERNS_PER_END` alone.

**Acceptance:**
- Rerun this check: at least the 12 earlier journeys found, and none later.
- `check_journeys`: 0 wrong.
- Planning time within 10% of today.
- The step-free and land-barrier filters (#270's `nearest_shore`, #273's JFK frontage) apply before the cap, as
  they do now.

**Not tested yet:** the route-aware rule itself. This baseline only shows the cap binds. The same journeys on the
typical-times planner (`typical_buses`, also nearest 12). Live buses, other days, and step-free trips.
