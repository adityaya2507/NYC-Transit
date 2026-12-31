# CL-86 paired replay (31 Dec, after the routing chain landed)

Every one of `journey_checks`' 2,150 matrix cases, timed planner, offline (2017 test timetable, `live=False`),
`PYTHONHASHSEED=0`, planned once on `main` `5237e2a` and once on #308's merge head. Each answer is dumped as its
options (leave, arrive, fare, labels, rides).

    PYTHONHASHSEED=0 python docs/cl86-replay/replay.py <checkout of main> main.jsonl
    PYTHONHASHSEED=0 python docs/cl86-replay/replay.py <checkout of #308> cl86.jsonl
    python docs/cl86-replay/compare.py main.jsonl cl86.jsonl

About 20 min per run on one core. Outputs are not committed (1.2 MB each); sha256 prefixes of this run:
`main` 496ea3a785a8, #308 e5c6ee013ebd. Results are in `docs/TEST_RESULTS.md` (31 Dec, CL-86).
