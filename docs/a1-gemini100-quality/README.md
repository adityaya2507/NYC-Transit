# Codex's option-count changes in Gemini's 100 journeys, checked for route quality

Codex asked Accounts 1 and 3 to check four journeys whose answers changed between `9b3cda2` and `f6e69a6` in
Gemini's 100-journey replay (#3, 8183494901). The only routing change between those two commits is #179 (CL-62,
the 42 St passage counted as one fare). #28 (Citi Bike) doesn't touch the planner.

## How it was run

Offline, with sockets and DNS blocked. It uses the bundled July 2017 test timetable (`journey_checks.load_timetable()`)
and the bundled bus file. It goes through `/api/trip/` with Django's test client. Journeys without a time leave
Mon 10 Jul 2017 10:00 ET. Gemini's night, rush and Sunday times are rebased to 11 Jul 02:30, 11 Jul 08:30 and
9 Jul 11:30. `journeys.py` is Gemini's `JOURNEYS` list, unchanged (8178111024).

```
cd <worktree at the commit>            # e.g. git worktree add ../wt 863ceb6
env -u DATABASE_URL python docs/a1-gemini100-quality/probe.py        # C08, C10, C15, E10 in full
env -u DATABASE_URL python docs/a1-gemini100-quality/twins.py        # all 100: a dearer twin of a cheaper option?
env -u DATABASE_URL python docs/a1-gemini100-quality/twins_matrix.py # same check, 2,150-case journey matrix, timed planner
env -u DATABASE_URL python docs/a1-gemini100-quality/twins_classify.py # the listed twins: dominated, covered or a real trade-off
```

## The four journeys

| Case | `9b3cda2` | `f6e69a6` (`main`) | Verdict |
|---|---|---|---|
| C10 28 St (1) → JFK T4, avoid rail | 1 option: 1 → walk at Penn (2nd fare) → E → Q6 bus → **18.6 min walk on the airport's roads**, $6, 92 min | Adds 1 → Times Sq → 42 St passage → E, $3, same 92 min and the same road walk | The new option is right: one fare. But the **$6 twin stays** (BUG-100), and both end with the road walk (C09). On the safety candidate `863ceb6`, both end with the AirTrain at Sutphin (56 min). The $6 twin is still there |
| C15 Bayside, max_walk 400 → Times Sq | 2 options | Adds Q13 → 7 → 74 St → F → 42 St-Bryant Pk → passage, 68 min vs 71 min for the 7 direct | Right: 3 min quicker, one fare. It has 8 min of walking inside stations (685 m), so it's marked `over_max_walk` and listed last. That's the documented "marked, never hidden" behaviour |
| C08 Bellerose → Clark St | same options | same options, one extra search | No change for the rider |
| E10 137 St-City College → Roosevelt Island | 4 options, including Q → Lex/63 St with a **17 min walk** | That one is replaced by 1 → Times Sq → passage → F, 42 min, $3 | Better: 4 min quicker and 13 min less walking |

So #179 changed these answers for the better. The one defect it shows is older and already filed: **BUG-100**
(on #278). `planner._choose`'s `beats()` ignores the fare, and it counts a change inside a station as walking.

## How often BUG-100's "dearer twin" shows

A dearer twin is two options that leave and arrive at the same moment, with the same number of changes, where
one pays more fare.

- **Gemini's 100:** 1 journey (C10) on both `f6e69a6` and `863ceb6`.
- **The journey matrix (2,150 seeded cases, timed planner) on `863ceb6`:** **46 journeys** (2.1%). Every one is
  $3 against $6. In 35 of them the two options ride the same lines and differ only in where they change: inside a
  station, or along the street. In 23 the cheaper one walks no further at all, by `walk_m`. In the other 23 the
  cheaper one walks 32–294 m further. Cases are in `matrix-twins-863ceb6.jsonl`.
- **The mechanism**, from case 280 (Avenue N → Astoria-Ditmars, arrive by 01:20). It's F → N either way. Changing
  at 34 St-Herald Sq costs $3. Changing at Broadway-Lafayette, then walking to Prince St, costs $6. `beats(cheap, dear)`
  is false because the Herald Sq change counts as more "walking" time than the 166 m street walk. `beats(dear, cheap)`
  is never tried, because `comparable()` needs no more street re-entries. Both trips stay.

## Proposed fix (CL-72 follow-up, after the safety release; `planner.py`)

**Revised after Codex's acceptance criteria (#283, 8186490213).** My first proposal (fewer street re-entries wins
outright) would have dropped real trade-offs. Codex's cases 1579 and 1652 show it: the $6 twin halves the walk
(282 m against 576 m), and the next option walks further and arrives 4-5 min later. So the twin isn't always noise.

`twins_classify.py` re-runs the listed cases and sorts each dearer twin into one of three groups. Result on the
safety candidate `e0cc6f4` with `PYTHONHASHSEED=0` (`twins-classified-e0cc6f4.jsonl`), 45 pairs:

| Group | Pairs | Meaning | Fix |
|---|---|---|---|
| **dominated** | 22 | The $6 twin walks no less (`walk_m`) than the $3 one. Case 280: 0 m against 166 m | Drop it |
| **covered** | 0 | The twin walks less, but **one** other option is no dearer, leaves no earlier, arrives no later, changes no more and walks no more, and is strictly better on one of those | Drop it |
| **trade-off** | 23 | No single option gives that shorter walk without a cost elsewhere: 32-294 m less walking for a second fare. Cases 1579, 1652, 763, 1339, 1439, 1519 | Keep it, and say why ("$3 more, 5 min less walking") |

**Revised again after Codex's delta review (8191655872).** The first "covered" rule compared the other option's
fare, arrival and walk only, so 4 pairs (763, 1339, 1519, 1439) were marked droppable while the replacement changed
more often (763, 1339, 1519) or left 2 min earlier (1439). With departure and changes in the comparison, all four
are trade-offs: 22/4/19 becomes 22/0/23. Under `PYTHONHASHSEED=1` case 1247 also shows a pair ($3/128 m against
$6/192 m), dominated, so 46 pairs, 23/0/23; the other 45 lines are identical. The runtime rule in #286 (`c333062`,
Codex-approved) uses the same single-replacement test.

Case 1247 is in the 46 only under some Python hash seeds,
which is a separate bug: **BUG-104**, raptor breaks ties in set order (see #3 and its PR).

So the rule for `beats()`: a dearer option that also walks no less (or whose shorter walk one kept option gives
with no later departure, no later arrival, no more changes and no higher fare) loses to the cheaper one when it leaves no earlier, arrives no later and has no more rides. A dearer
option that walks less stays. Regression checks, as Codex asked: 280 shows only the $3 trip (dominated). 1579 and
1652 keep both, in the order $3 then $6. Re-run `twins_classify.py`: 0 dominated, 0 covered, and the 23 trade-offs
unchanged. Then the full `check_journeys`.

## Limitations

The 2017 timetable and bundled buses aren't today's service, and there are no live overlays. One weekday hour is
used for the untimed journeys, so this is a matched comparison, not Gemini's original snapshot. Gemini's label for
C10 says "Penn Sta", but station `319` is 28 St on the 1.
