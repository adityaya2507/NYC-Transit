# CL-82: a trip that pays twice leads only when it clearly beats a cheaper one (BUG-105)

**Before.** `planner._choose` put a $6 trip first over a $3 one only when it saved 5 minutes
(`SECOND_FARE_MIN_SAVING_SECONDS`), but it counted a trip as paying twice only for a walk along the street between two
subway trains (`_street_reentries`). A second fare at a second bus-subway transfer, or at Bowling Green after the SIR
and the ferry (BUG-102), wasn't counted, so the dearer trip led even when the $3 one arrived 2-3 minutes later.

**After.** `planner._cheaper_lead`: the lead (the quickest, after the express-bus rule) gives way to the best cheaper
trip on OMNY alone (no railroad, NYC Ferry or express-bus ticket, and priced) when it saves less than 5 minutes over
it. Dearer means a street re-entry (unchanged) or a higher fare total. Each extra fare must earn its 5 minutes ($9 to
$6, then $6 to $3). A trip that pays along the street gives way to one inside the gates that costs the same, never
to one that costs more (Codex on #296: $6 along the street had given way to $9 inside the gates). For arrive-by trips "saves" means "sets off later". Only the order changes: no option is added or
dropped, and the dearer one keeps its `fastest` label.

## Evidence (offline, 2017 test timetable, `PYTHONHASHSEED=0`)

BUG-105's examples, on CL-73's head (#289):

| Trip | Before (first option) | After (first option) |
|---|---|---|
| 4 Av-9 St → (40.7223, -73.7785), Wed 21:00 | D > E > Q45 > Q17, $6, 22:32:36, 282 m | D > E > Q45, $3, 22:35:06, 826 m |
| 65 → (40.5931, -74.1333), Wed 12:00 | D > R > SIF > S61 > S57, $6, 14:08:36 | D > R > SIF > S61, $3, 14:11:00 |
| (40.6328, -73.8992) → 190 St, Wed 08:00 | B103 > B42 > L > A, $6, 09:34:30 | B42 > L > A, $3, 09:37:30 |

Journey matrix (2,150 cases), `compare_leads.py`: the lead changes in **11** cases, all of them SIR > ferry > a
subway from Bowling Green or South Ferry for $6 (BUG-102, fixed separately by CL-74 #281) giving way to the R, W or N
from Whitehall St for $3, 1.5 to 4.5 minutes later, and walking less in 10 of 11. Every other case is unchanged.
One line per changed case in `leads-changed.jsonl`.
