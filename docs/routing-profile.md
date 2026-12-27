# CX-29 · Where the timed planner spends CPU

On 25 December 2026 at bb5cb92, 13 offline matrix journeys made 80 RAPTOR calls
per pass. Search took **92.2% of warm planner thread CPU**. The next investigation
for Claude Account 1 and Codex is whether repeated searches produce distinct
useful options. Do not remove a search on this evidence. Different constraints
can yield similar routes, and later searches may protect accessible, lower-fare
or disruption-free alternatives.

## Results

The same process planned the same trips twice, in matrix order. The bus schedule
was loaded before the first pass. Neither pass includes initial fixture loading.
The first pass builds routing contexts as needed. The second reuses them.

| Stage | First pass, CPU ms | Second pass, CPU ms |
|---|---:|---:|
| Planner context | 800.66 | 0.50 |
| Bus and ferry extras and network merge | 550.06 | 558.77 |
| RAPTOR rounds, goal checks and search setup | 9,758.00 | 9,346.46 |
| Reconstruct paths, remove backtracking and adjust departures | 42.70 | 37.09 |
| Rank candidates, build legs and price options | 29.81 | 28.94 |
| Other planner and fixture wrapper work | 214.91 | 160.49 |
| **Total** | **11,396.14** | **10,132.26** |

Separately, reading and decoding the compressed 2017 timetable took 128.48 ms
and constructing the timetable object took 83.68 ms. These are fixture costs,
not a cold start measurement for a full current GTFS build.

Both passes sent 124 candidates to the ranking function and returned the same
serialized option lists for all 13 cases. Each option passed the existing ride
chronology checks. Times Square to Coney Island and Staten Island Mall to
Times Square each made seven searches. The remaining eleven cases made six
each. Warm CPU ranged from 279.7 ms (Tottenville to Coney Island) to 1,534.4 ms
(Times Square to Coney Island). This spread makes a single-route estimate fragile.

The 1.26-second reduction across the second pass is a warm-up observation on
unchanged code. Context creation accounts for about 800 ms of the difference.
No speedup claim, capacity projection or release threshold follows from two passes.
The timers use thread CPU and exclude background workers and time spent waiting.
Nested stages are subtracted from their parents. The residual includes search
orchestration, station selection, test scaffolding and timer overhead.

## Scope and next check

The matrix includes all five boroughs and both airports, using the repository's
subway fixture and bundled bus schedule with substitute service dates. External
network calls are blocked. Optional search deadlines are disabled to keep work
comparable. A real request may stop earlier. No provider freshness, accessibility
or disruption guarantee follows from these samples.

Before considering a shared planner change, coordinate with Account 1, measure
the cost and unique results of each search and require a material gain. Compare
at least 500 paired journeys including accessible and disrupted trips, preserving
arrival and departure times, transfer feasibility, fares and ordered alternatives.
The experiment in #72 remains on hold. No service changes or rollback are needed.

## Reproduction

Use the test requirements and a fresh process at bb5cb92. Save the following
Python block outside the checkout as profile_matrix.py and run from the repo root.

```sh
PYTHONHASHSEED=0 TIMETABLE_DOWNLOAD=0 DATABASE_URL='' OLD_DATABASE_URL='' \
  python manage.py shell < /path/to/profile_matrix.py
```

```python
from collections import Counter
from contextlib import ExitStack
import json
from time import thread_time_ns as clock
from unittest.mock import patch
from myapp import router, planner, timetable, buses
from myapp.test_routing_matrix import CASES, FIXTURE, RoutingMatrixTests

totals = Counter()
calls = Counter()
samples = []
active = []

def instrument(fn, stage):
    def measured(*args, **kwargs):
        start = clock()
        active.append(0)
        try:
            result = fn(*args, **kwargs)
            if stage == "choose":
                calls["candidates"] += len(args[0])
            return result
        finally:
            elapsed = clock() - start
            totals[stage] += elapsed - active.pop()
            calls[stage] += 1
            if active:
                active[-1] += elapsed
    return measured

with ExitStack() as stack:
    for path in ["socket.socket.connect", "socket.getaddrinfo"]:
        stack.enter_context(patch(path, side_effect=AssertionError("offline")))
    stack.enter_context(patch.object(planner, "EXTRA_SEARCH_BUDGET_SECONDS", float("inf")))
    matrix = RoutingMatrixTests()
    start = clock()
    raw = timetable._read(FIXTURE)
    parsed = clock()
    matrix.table = timetable.Timetable(raw)
    print("read and parse ms", (parsed-start)/1e6, "index ms", (clock()-parsed)/1e6)
    assert buses.current(wait_seconds=60) is not None
    for module, names, stage in [
        (planner, ["_context"], "context"),
        (planner, ["_bus_extras", "_ferry_extras", "_merge_network"], "network"),
        (router, ["raptor"], "search"),
        (router, ["_reconstruct", "_no_backtracking", "_leave_late"], "paths"),
        (planner, ["_choose"], "choose"),
    ]:
        for name in names:
            stack.enter_context(patch.object(module, name, instrument(getattr(module, name), stage)))
    for run in range(2):
        totals.clear()
        calls.clear()
        answers = []
        for a, b, day, hour, minute, *_ in CASES:
            before = totals.copy()
            count = calls["search"]
            start = clock()
            when, result = matrix.plan(a, b, day, hour, minute)
            duration = clock() - start
            totals["other"] += duration - sum((totals - before).values())
            options = result["options"]
            assert options
            for option in options:
                matrix.check_rideable(option, when, a + " to " + b)
            answers.append(json.dumps(options, sort_keys=True))
            print(run, a, b, round(duration/1e6, 1), calls["search"]-count, len(options))
        print("ms", {k: round(v/1e6, 2) for k,v in totals.items()}, "total", round(sum(totals.values())/1e6,2))
        print("calls", dict(calls))
        samples.append(answers)
    print("identical", sum(a==b for a,b in zip(*samples)))
```
