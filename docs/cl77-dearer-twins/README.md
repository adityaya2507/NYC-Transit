# CL-77: no dearer twin beside a one-fare trip (BUG-100)

**What changes for riders:** the planner no longer offers a trip that costs more and gives nothing for it. Avenue N →
Astoria-Ditmars (journey-matrix case 280) showed F > N twice at the same times: changing at Herald Sq for $3, and
changing at Broadway-Lafayette then walking along the street to Prince St for $6. Now only the $3 one shows.
Bedford Park Blvd → 8 St-NYU (Wed 23:40) loses D > walk > N for $6, a minute after D > Q for $3.

**What stays:** a dearer trip that saves walking at that time (cases 1579 and 1652: $6 to walk 282 m instead of 576 m)
keeps its place after the $3 one, with its "least walking" label. That's Codex's acceptance criterion on #283
(8186490213).

## The rule (`planner._drop_dearer_twins`, after the options are built in `_choose`)

An option is dropped when another option still offered:
- is cheaper (both fares priced: never a railroad or NYC Ferry ticket the app can't price),
- boards the same first train, or a line making the same ride (the 2 and the 3),
- sets off no earlier, arrives no later and changes no more often,

and the dearer one's walk isn't the reason to pay: it walks no less (`walk_m`) than that cheaper option, or another
option still offered, no dearer and arriving no later, walks no more.

Options are dropped one at a time, dearest first, each judged against those still kept, so two twins can't remove
each other's reason to stay. The order of what's left is unchanged, and the labels are worked out afterwards.

The "different line from the start" backup now picks one fare first (as the train-after-the-bus backup already did).

## Why a different first line is kept

The first version dropped any dominated dearer option, whatever it boarded: 85 of the 2,150 journeys lost one, and 49
of those were the only option boarding another line (DeKalb Av → Jackson Av: R > walk > 2, $6, 12 min after Q > 2).
Those are there on purpose, for when the first line is delayed (`_choose`'s "different line from the start" rule,
CL-46's train after the bus). Whether a $6 backup is worth showing is a product question, not a twin, so this PR leaves
it to ChatGPT. Five such pairs remain in BUG-100's list (cases 122, 832, 904, 1439, 1728).

## Results (offline, 2017 test timetable, `PYTHONHASHSEED=0`, on `main` `f6e69a6` + this change)

| Check | Before | After |
|---|---|---|
| `twins_classify.py` on the 46 listed cases (#283) | 43 pairs: 22 dominated, 4 covered, 17 trade-offs | 22 pairs: **17 trade-offs (identical)**, 5 that board another first line (kept, above) |
| `count_drops.py`, all 2,150 journeys | | **31 journeys lose one option each** (1.4%): 30 are $6 against $3, 1 is $9 against $6; 23 are exact twins (same times and changes), the other 8 are slower for more money: they arrive 3–12 min later, or leave 2–9 min earlier for the same arrival. List: `drops-main-f6e69a6.jsonl` |
| `check_journeys`, timed (before: Account 2's run on `1457264`, same planner) | 0 wrong, 13 step-free refused | 0 wrong, 13 step-free refused |
| `check_journeys`, typical | 0 wrong, 3 refused | 0 wrong, 3 refused |

## Limitations

- The typical-times planner (`transit.plan_trip`, used before the timetable loads) isn't changed: `transit.py` is in
  the safety release. It has its own option rules; checking it for twins is a follow-up.
- Fares are the app's own (`fares.py`). CL-74 (#281) makes some SIR trips cheaper, which can change which options
  count as twins; re-run `count_drops.py` after it merges.
- One weekday or weekend hour per journey, the 2017 timetable and the bundled buses; no live data.
