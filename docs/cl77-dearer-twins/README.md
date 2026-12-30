# CL-77: no dearer twin beside a one-fare trip (BUG-100)

**What changes for riders:** the planner no longer offers a trip that costs more and gives nothing for it. Avenue N →
Astoria-Ditmars (journey-matrix case 280) showed F > N twice at the same times: changing at Herald Sq for $3, and
changing at Broadway-Lafayette then walking along the street to Prince St for $6. Now only the $3 one shows.
Bedford Park Blvd → 8 St-NYU (Wed 23:40) loses D > walk > N for $6, a minute after D > Q for $3.

**What stays:** a dearer trip that saves walking at that time (cases 1579 and 1652: $6 to walk 282 m instead of 576 m)
keeps its place after the $3 one, with its "least walking" label. That's Codex's acceptance criterion on #283
(8186490213).

## The rule (`planner._drop_dearer_twins`, after the options are built in `_choose`)

An option is dropped only when **one** other option offered is, all at once:
- cheaper (both fares priced: never a railroad or NYC Ferry ticket the app can't price),
- boarding the same first train, or a line making the same ride (the 2 and the 3),
- setting off no earlier, arriving no later, changing no more often and walking no further (`walk_m`).

That one option is at least as good in every way and costs less, so nothing is lost. A shorter walk from one option
and the same times from another don't add up to a reason to drop (Codex on #286: in step-free case 763 the $6 E > 2
walks 288 m with one change; the $3 E > 2 walks 320 m, and the only shorter walk, 243 m, needs two changes. In 1519
the $6 A > R walks 160 m with one change; walking less needs three). Because the fare is strictly lower, two options
can never drop each other, and the order of those left is unchanged. Labels are worked out afterwards.

## Why a different first line is kept

The first version dropped any dominated dearer option, whatever it boarded: 85 of the 2,150 journeys lost one, and 49
of those were the only option boarding another line (DeKalb Av → Jackson Av: R > walk > 2, $6, 12 min after Q > 2).
Those are there on purpose, for when the first line is delayed (`_choose`'s "different line from the start" rule,
CL-46's train after the bus). Whether a $6 backup is worth showing is a product question, not a twin, so this PR leaves
it to ChatGPT. Four such pairs remain in BUG-100's list (cases 122, 832, 904, 1728), and 1439's $6 J > 1, which also saves walking.

## Results (offline, 2017 test timetable, `PYTHONHASHSEED=0`, on `main` `f6e69a6` + this change)

| Check | Before | After |
|---|---|---|
| `twins_classify.py` on the 46 listed cases (#283) | 43 pairs: 22 dominated, 4 "covered", 17 trade-offs | 25 pairs: **the 17 trade-offs (identical)**, the 4 "covered" ones kept (763, 1339, 1439, 1519: under the corrected rule no single option covers them, as Codex found), and 4 that board another first line (kept, above) |
| `count_drops.py`, all 2,150 journeys | | **27 journeys lose one option each** (1.3%): 26 are $6 against $3, 1 is $9 against $6; 19 are exact twins (same times and changes), the other 8 are also 2–12 min slower. Each of the 27 has one kept option no worse in every way (checked). List: `drops-main-f6e69a6.jsonl` |
| `count_drops.py` again on `1ca687a` (`main` with the safety release, #285's fixed tie order, #288 and #290/#295) | | **27 journeys, 28 options.** Case 1247 now drops both $6 versions of SI > SIF > N > 1 beside the $3 one: it's the BUG-104 case, now the same on every worker. 891 no longer has a twin, and 941 has a new one ($6 2 > 4 walking 442 m beside $3 2 > 4 walking 192 m). Every drop still has one kept option no worse in every way. List: `drops-1ca687a.jsonl` |
| `check_journeys`, timed (before: Account 2's run on `1457264`, same planner) | 0 wrong, 13 step-free refused | 0 wrong, 13 step-free refused |
| `check_journeys`, typical | 0 wrong, 3 refused | 0 wrong, 3 refused |

## Limitations

- The typical-times planner (`transit.plan_trip`, used before the timetable loads) isn't changed: `transit.py` is in
  the safety release. It has its own option rules; checking it for twins is a follow-up.
- Fares are the app's own (`fares.py`). CL-74 (#281) makes some SIR trips cheaper, which can change which options
  count as twins; re-run `count_drops.py` after it merges.
- One weekday or weekend hour per journey, the 2017 timetable and the bundled buses; no live data.
