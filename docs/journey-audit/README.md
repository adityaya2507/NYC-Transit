# CX-26 · Scheduled journey comparison v1

Local app at c140ff4, replayed on 90b05b0 with identical records. This is an offline schedule study for Muse to verify.
No production or external planner calls. No live disruptions, wheelchair constraints, traffic,
or platform access times were modelled. The comparison uses Account 2’s reported release SHA from #146. No live deployment was queried.

## Evidence

The app returned options for 100/100 requests. This is coverage only. Strict top-option checks
passed on 28/100. Another 40 need a walk, access or transfer check. The other 32 cross Staten Island
by ferry and remain unverified. No claim that the remaining options are wrong.

| Measure | Current baseline | CL-48 at e23f3b5 |
|---|---:|---:|
| Strict top checks among schedule-only cases | 28/68 | 29/68 |
| Strict and within 5 / 10 min | 28/68 / 28/68 | 29/68 / 29/68 |
| Strict and within 10% / 20% | 28/68 / 28/68 | 29/68 / 29/68 |
| Strict and within 10 min or 20% | 28/68 | 29/68 |
| Competitive checked alternative below first | 14/68 | 14/68 |
| Median / p90 top arrival gap, all 68 including unchecked walks | 0 / +0.5 min | 0 / +0.5 min |

These are conservative counts, not measured product accuracy. Do not use them to declare the
95% feasibility or 90% competitiveness target met. Walking can beat the restricted reference.
A faster result is counted within a margin only when it passes the checks. A strict pass requires
ordered times, every ride's adjacent stop pairs, direction and departure times matching one
raw GTFS trip, exact endpoints, no street walking, sufficient change time, matching transfer
count and a simple full-fare check ($3 subway, $0 for an internal SIR ride outside fare stations).
No fare cap or concession modelling. This does not independently prove accessible pathways.
The app uses departure times at alighting stops, while the reference uses raw arrivals.

### First post-fix replay · [#148](https://github.com/adityaya2507/NYC-Transit/pull/148)

With the 14ac9b5 harness, compared 90b05b0 and e23f3b5 offline. All 125 inputs and raw
reference paths matched by ID. Both builds returned options for all cases. Only three
option sets changed. Replace the matching baseline options by ID with those from
`cl48-delta.jsonl` to reproduce the right column above.

| Case | Effect on the first option |
|---|---|
| 31 | M/6/5 replaces M/5. Both arrive at 18:51:30. Two changes instead of one, $3 instead of $6. Short transfer gone, walking still unverified. A different route cannot establish that the old fare was fixed. |
| 64 | Same F/7 rides and arrival. Leave 78 seconds earlier. Reported walking rises from 429 to 512 m because the planner converts elapsed walk time into metres. Check walking limits separately. |
| 77 | 4/3 replaces 4/L plus walking. Arrival 30 seconds later. This accounts for the extra strict pass. |

The previously reserved 25 cases now have frozen reference and baseline results in
`holdout.jsonl`. Every recorded option matched across versions. Both had 11 strict and
competitive first choices among 17 schedule-only cases, two checked competitive alternatives
and eight ferry scenarios. No improvement was observed on this set. Use a new seed for
future blind validation. The published set remains a regression check.

### Fare ranking replay · [#150](https://github.com/adityaya2507/NYC-Transit/pull/150)

On 25 December, ran the b4958f0 harness on main f2e9942 and CL-49 at 38e68ac.
Both runs used the same pinned schedule and matched all 125 frozen references.
Main reproduced the preceding CL-48 results exactly, including all alternatives.
To reconstruct main, apply `cl48-delta.jsonl` to the original 100 and append
`holdout.jsonl`. For CL-49, replace the options for the 16 IDs in `cl49-delta.jsonl`.
The published holdout is now a regression sample, no longer a blind test.

| Measure | Original 100, main → CL-49 | Held-out 25, main → CL-49 |
|---|---:|---:|
| Trips returning options | 100 → 100 | 25 → 25 |
| Total options | 145 → 152 | 40 → 41 |
| Strict competitive first choices, scheduled only | 29 → 37 of 68 | 11 → 12 of 17 |
| Competitive checked alternative below first | 14 → 11 of 68 | 2 → 2 of 17 |
| Median / p90 signed gap in minutes, scheduled only | 0 / +0.5 → 0 / +0.5 | 0 / 0 → 0 / +1.5 |
| Lower minimum fare across all options | 4 cases | 1 case |

Among the 100, 12 first choices went from $6 to $3. Six arrived at the same time,
case 62 arrived one minute earlier, and cases 7, 19, 32, 36 and 43 arrived 90–270
seconds later. Case 68 now leads with R/F/D at $3, arriving at 18:20, with the $6
R/D still available. Case 31 remains on M/6/5 and avoids the short change.
Among the held-out cases, 107 alone changed its first choice, saving $6 at the
cost of 4.5 minutes. Across all 125 cases, no earliest available arrival became
later and no minimum available fare rose. This compares times and model fares,
not the identity of every route or its accessibility. Some previously lower-ranked
choices now appear first. An increase in checked first choices cannot establish
real-world accuracy. The separate ferry scenarios remain unverified.

### Same inputs across application versions

Ran the identical harness against local checkouts. The static timetable and all 100 reference
paths matched exactly. `release-delta.jsonl` contains the old options for the 49 cases whose
serialized results changed. Substitute those options by ID in baseline.jsonl to recover the old run.

| Metric | d575a29 (release checkout) | 90b05b0 (main checkout) |
|---|---:|---:|
| Returned a route | 100/100 | 100/100 |
| Strict top checks and competitive | 23/68 | 28/68 |
| Competitive alternative below first | 10/68 | 14/68 |
| Median / p90 signed gap in minutes | 0 / +0.5 | 0 / +0.5 |

Of 100 top arrivals, 85 were unchanged, 13 later and 2 earlier. These differences include
ferry scenarios. Changes in gates, transfer assumptions and walking affect comparability.
Case 68 needs particular attention. The first choice changed from R/E/D ($3, two transfers)
to R/D ($6, one transfer, 211 m walking) arriving 7.5 minutes later. Verify whether the earlier
transfer was feasible before treating this as a regression. Case 2 saves a transfer but arrives
10 minutes later than the release option and 5 minutes later than the reference.

### Separate Bellerose regression

Used the test origin and Clark St station ID from #145, the pinned subway schedule, bundled
buses, default modes, no live data and no optional search deadline. Local checkouts of
90b05b0 and 18ff4ee returned the same following bus-led choices on these three dates.
The 2017 fixture reproduces a different service pattern. This is not a recreation of live conditions.

| New York departure | Bus-led option | Arrival | Walk | Model fare |
|---|---|---|---:|---:|
| 2026-12-25 21:29 | Q43/E/3 | 23:04 | 685 m | $6 |
| 2026-12-27 21:29 | Q43/E/3 | 23:04 | 685 m | $6 |
| 2026-12-30 08:00 | Q43/F/A | 09:31 | 672 m | $3 |

Account 1 to trace candidate generation and ranking on #145. A missing F alternative is not
proof that a competitive F trip exists at that hour.

#### CX-35 · Christmas morning, Q43 → F → N report

The screenshot reports 10:23–12:07, 104 min, 1.1 km walking, two changes,
$6 and “Fastest”. The exact endpoints, travel date, device time zone and transfer
stations were unavailable. This separate named case assumes Christmas 2026 at
10:23 EST (15:23 UTC), the public #145 test point (40.7330, −73.7165), and
Clark St station 334 or its map point (40.6975, −73.9931). It does not change
the 100 or 25 scores. **No matching F → N result was reproduced.** The $6
charge in the screenshot remains unverified.

From the root, use the pinned subway archive identified below and bundled buses.

```sh
PYTHONHASHSEED=0 python -m scripts.bellerose_audit /path/to/gtfs_subway.zip
python manage.py test myapp.test_bellerose_audit myapp.test_journey_audit
```

The archive's calendar_dates adds Sunday and removes Weekday on Dec 25. The bus
schedule reported exact date coverage. These are published schedules. No real-time
observations, planned-work overrides, phone location or device clock were available.
The script disables the optional search deadline and records Q43 candidates before
selection as well as the returned Q43 options. The last two probes exclude Q36 and
rail and restrict subway lines to F/N or J/Z/A/C. They test feasibility, not ranking.

| b2afac1 selection | Leave EST | Arrive EST | Minutes | Walking | Modeled payments |
|---|---|---|---:|---:|---|
| Station, Q43/F/3 | 10:29:06 | 12:00:30 | 91 | 653 m | $3 + $0 + $3 |
| Point, Q43/F/3 | 10:29:06 | 12:01:30 | 92 | 717 m | $3 + $0 + $3 |
| Point, F/N probe, Q43/F | 10:29:06 | 12:05:06 | 96 | 634 m* | $3 + $0 |
| Point, J/Z/A/C probe, Q43/J/A | 10:29:06 | 12:08:12 | 99 | 563 m* | $3 + $0 + $0 |

I checked the F, 3, J and A separately against the archive's Sunday service.
Each boarding and alighting station and time pair matched a single GTFS trip.
The request time is earlier than the suggested departure. Durations use the
suggested departure. Neither default Q43 option was labeled fastest. A Q43/F
candidate reached selection for the point but was omitted. No Q43/F/2 was seen.

- **F → 3.** Board Q43 at Hillside Av/Little Neck Pkwy at 10:34, alight at
  Hillside Av/179 Pl at 10:58, use the SW elevator at 179th Pl and Hillside,
  board F at 11:03:30, alight at 11:39:30, then ride the 3 from 11:44 to
  12:00:30. At 42 St-Bryant Pk the planner marks the link from
  D16 to Times Sq 127 as outside and charges again for the 3. The pinned
  transfers file lacks that direct link. This does not settle whether a rider
  could use the shuttle passage inside fare control at this hour. Account 1
  is checking the passage and ranking. The point case uses Clark St & Henry St.
- **F → Jay St and walk.** Following that same Sunday F trip
  `BFA26GEN-F050-Sunday-00_066350_F..S69R` in raw stop_times gives Jay St
  at 11:56:30. From the SW Jay St & Metrotech Walk exit, the app's distance
  model estimates 10.5 minutes to the point, arriving 12:07 (about 98 min
  from suggested departure, $3). This is a constructed comparison, not a
  returned option or a verified walking route.
- **F → N.** Staying inside Herald Square (D17 → R17) gives $3 total in the
  fare model. The F reaches it at 11:41, with a published 180-second transfer.
  The next southbound N (`BFA26GEN-N061-Sunday-00_068400_N..S36R`) leaves
  11:49:30, going from Canal directly to Atlantic Av at 12:10. Its Ashland Pl
  & Hanson Pl exit is about 1.89 km straight-line from the point. Even before
  the estimated 29.6-minute walk, this is later than the reported arrival.
  It cannot explain the screenshot via that connection.
- **J → A.** The probe changes from Q43 at Sutphin Blvd/Jamaica Av, enters at
  Sutphin Blvd & Archer Ave, and changes in-system at Broadway Junction.
  J 11:23–11:46:30, A 11:49:30–12:04:30. The A exit is at Cadman Plaza West
  and Cranberry St.
  No Z or C variant appeared in the Q43 candidates.

\* Both constrained probes on b2afac1 have disconnected final walks. On #169
(`0731182`), the F option starts the walk at York St instead of High St and
arrives 12:05:48 (97 min, 1,069 m), while the A option starts at High St instead
of a bus stop and arrives 12:08:30 (99 min, 691 m). Both remain $3. The tests
check the interval, fare boundaries and disconnected-leg detector. Real-world
entrance access, the reported route and the production build remain unverified.

### Largest signed gaps among 68 schedule-only pairs

Positive values mean the reference arrives first. Times start at the requested departure, including
initial wait. A gap alone does not establish a defect. The transfer below was checked separately.

| Case | Station IDs | Gap min | Review |
|---|---|---:|---|
| 69 | 84 → 196 | 8.2 | verify access walk, verify walking |
| 68 | 262 → 151 | 8.0 | verify transfer walk, verify walking |
| 2 | 372 → 130 | 5.0 | schedule checks passed |
| 78 | 427 → 321 | 3.8 | verify access walk, verify walking |
| 31 | 97 → 418 | 2.0 | check transfer time, verify walking |
| 62 | 321 → 91 | 1.0 | verify access walk, verify transfer walk, verify walking |
| 58 | 179 → 392 | 0.5 | schedule checks passed |
| 86 | 311 → 435 | 0.5 | schedule checks passed |
| 18 | 198 → 107 | 0.3 | verify access walk, verify walking |
| 1 | 417 → 423 | 0.0 | schedule checks passed |

**BUG-70 · transfer timing fixed in #148 at f2e9942.** Reproduced case 31 on 90b05b0. The top option
alights the M at Lexington Av/63 St at 18:02:30 and boards the 5 at 59 St at 18:07:00.
The planner uses a 4.4-minute outside walk. The directed GTFS transfer and the app’s
`passage_minutes("223", "400", 0)` require five minutes. The M arrives and leaves
at the same instant in stop_times, so dwell time cannot explain the 30-second deficit.
Account 1 added a minimum-time regression in #148. See the paired replay above.
The original M/5 fare is a separate question under BUG-72 in #150. No runtime change in this audit.

Muse to verify #69 (a final walk versus reversing at 197), #68 (street transfer versus an
extra train) and the out-of-system fare rule independently. Case 2's reference boards at the exact request time and takes an extra
transfer. A later arrival on a simpler trip can be intentional. Keep the separate rider-reported
Bellerose → Clark St example outside these scores. The precise rider time zone and street versus station choice remain unverified. No personal address is in this dataset.

## Reproduction

Source: MTA [static subway GTFS](https://rrgtfsfeeds.s3.amazonaws.com/gtfs_subway.zip), fetched
2026-12-25 16:08 UTC, last modified 2026-10-28 16:39:52 UTC. SHA-256
`acb122715bd90aeacf61f4559722ccf0b7de9c63317200a6dd7480246488f1e6`.
This URL rotates. Preserve the matching local archive separately. The runner rejects a changed
archive. No provider requests occur during the run. Use the project test environment, Python 3.12,
a trusted archive and a fresh output filename.

```sh
TIMETABLE_DOWNLOAD=0 python manage.py test myapp.test_journey_audit
PYTHONHASHSEED=0 python scripts/journey_audit.py /path/to/gtfs_subway.zip run.jsonl
```

The second command emits rows and run.jsonl.report.json with per-case metrics, top ten and group
counts by ordered borough pair, scheduled duration, time, period, mode and source coverage.
Compare rows by ID. A schedule change requires a new study. The runner checks the stored inputs
and rejects changed references before producing scores. After a fix repeat against the same source
and run again with a different output name and --holdout. Do not tune against the holdouts.
For another SHA, run this same harness and frozen inputs in a clean isolated checkout and
record the application SHA separately. Avoid mixing deployed and development results.

- Input IDs are public station IDs in myapp/data/stations.json. Seed 20261225 picks four distinct
  ordered pairs for each of the 25 borough combinations. 20 same-borough and 80 cross-borough,
  22 hub-adjacent and 18 late-night. Hub bias is intentional. Seed 20261226 reserves one extra
  pair per combination excluding all earlier pairs. No outcome-based resampling.
- New York local departures on 29 Dec 2026 at 08:15, 13:15, 17:30 or 23:10. Cross-island
  cases use Saturday 9 Jan 2027 at 13:15. Full timestamps are stored per row. Subway, SIR
  and Staten Island Ferry only, no bus or commuter rail, default walking, no step-free filter.
  The local timed planner runs without live data, alerts or the optional search time limit.
- The independent scan uses raw calendar exceptions, previous/current/next service days,
  stop sequence, trip continuity and directed GTFS transfers with a 60-second minimum.
  Board within six hours. No street shortcuts or implicit transfers. The app and scan share
  the source archive and station IDs, not the timetable compiler or routing algorithm.
  The ferry scenario assumes half-hourly sailings, 25 minutes crossing and 10 minutes
  at terminals. These are modelling assumptions, excluded from all verified counts.
- In baseline.jsonl times are seconds from local midnight, possibly beyond 86400. The
  reference leg fields are route, origin, destination, departure, arrival, direction.
  App rides put direction before departure and arrival. Fares are USD, walking is metres.
  scores.csv is a flat view of the report. A flag requests investigation, not a confirmed bug.
  External planner verification, exact walking paths and fare review remain with Muse.
