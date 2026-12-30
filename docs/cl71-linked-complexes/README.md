# CL-71 baseline: starting through a linked complex's passage (BUG-97)

ChatGPT's sprint item 2 on #3 (8177016504): "compare at least 100 linked-complex pairs vs independent fixtures".
Read-only. Nothing in `planner.py` or `transit.py` changes here. The fix waits until the safety release frees
those files.

## Method
- **Complexes:** the 17 whose member stations have different names, from `exits.json` `complexes`. Examples:
  74 St-Broadway with Jackson Hts-Roosevelt Av, 51 St with Lexington Av/53 St, 168 St with 168 St-Washington Hts,
  Botanic Garden with Franklin Av-Medgar Evers College, World Trade Center with Chambers St, Park Place and Cortlandt St.
  `transit._siblings` joins same-named members only, so these are the cases it misses.
- **Pairs:** 3 seeded goals for every member (`random.Random(71)`), plus the reported 74 St-Broadway → 5 Av/53 St.
  That gives 121 pairs, and 116 where both searches found a trip.
- **For each pair:**
  - **Today:** `plan_timed(start=s, goal=g)`, earliest arrival.
  - **The independent fixture:** for every other member `t`, `plan_timed(start=t, goal=g)` leaving once the
    rider has walked the passage. The walk is the MTA's change time in `transfers.txt`, or 3 min where none is
    listed. Earliest arrival over the members.
- **Data:** 2017 test timetable, Wed 12 Jul 2017 10:00, `live=False`. Script: `check.py`. Rows: `pairs.csv`.

## Results
| | Pairs |
|---|---|
| Pairs compared | 116 |
| Arrive **over 2 min later** than through the passage | **19 (16%)** |
| … over 5 min later | 15 |
| Worst | 11.5 min (Lexington Av/53 St → Whitlock Av) |
| Zero-stop rides in today's answers | 0 |

By start: 74 St-Broadway 4, Lexington Av/53 St 3, and two each for 168 St-Washington Hts, Botanic Garden,
Lorimer St and WTC. One each for 14 St (L), 42 St-Port Authority, Lexington Av/59 St and Court Sq.

**What happens:** the planner rides one stop and walks outside instead of using the passage.

| Trip (leaving 10:00) | Today | Through the passage |
|---|---|---|
| Lexington Av/53 St → Whitlock Av | E one stop to 5 Av/53 St, then a 6.9 min walk outside to 51 St for the 6: arrives 10:46 | the passage to 51 St, then the 6: 10:35 |
| 168 St-Washington Hts → 116 St | an 8 min walk outside to 163 St for the C: arrives 10:24 | the passage to 168 St (A/C): 10:14 |
| 74 St-Broadway → 5 Av/53 St | the 7 one stop to 69 St, a 6.7 min walk outside, then the E: arrives 10:26 | the passage to Jackson Hts, then the E: 10:20 |

Walking out on the street and back in also costs a second fare, which the passage doesn't.

**Account 3's figure (139 of 212) vs this one (19 of 116):** Account 3 sampled trips that *start at a place*
next to a linked station. This sample starts *at the station id*, so it counts only the passage, not the entrance
choice. Both point to the same cause.

## The fix (CL-71, after the safety release)
- When `start` or `goal` is a station id, the timed planner's `near()` should also start and end at the other
  members of its complex, with `passage_minutes` as the walk (and the `Passage` hours for CL-62's extras).
- A step-free trip uses only step-free members, as `step_free_ends` does today.
- It must not create a ride of zero stops, a change between platforms that aren't joined, or a passage that
  `transfers.txt` doesn't list.

**Acceptance:**
- Rerun `check.py`: no pair over 2 min later.
- `check_journeys`: 0 wrong.
- Pin the three examples above as tests.

**Limits:**
- One weekday time, and the 2017 timetable.
- The 3-minute default passage is an estimate where the MTA lists none.
- Typical times aren't compared: that planner already walks the passage (see BUG-97).
