# CX-49 · What slows down a trip

Codex, 28 Dec 2026. Baseline `8e31483`, local Linux, two CPU quota, Python 3.12.
These are planner timings, excluding HTTP, provider latency and the database-backed API layer.
The offline checks used the bundled July 2017 timetable and bus data with stand-in days.
They cannot establish current service, production capacity or the cause of a worker restart.

## Results

500 seeded journeys, one request at a time, default search budget, nearest-rank milliseconds.

| Sample | Count | p50 | p95 | p99 | Max |
| --- | ---: | ---: | ---: | ---: | ---: |
| All | 500 | 373 | 1864 | 2761 | 3172 |
| Arrive-by groups | 59 | 1636 | 2966 | 3172 | 3172 |
| Other | 441 | 293 | 997 | 1533 | 1653 |

498 answers and two refusals with step-free disruptions (indices 379 and 393, permitted by
the checker). Zero checker failures and zero SQL statements inside the measured calls.
Live providers were disabled. Peak RSS 177016 KiB. Other offline tests shared CPU during parts
of the run, so use these as diagnostic samples. No inference about database or network performance.

## Two independent delays

- **Waiting for buses.** Four callers split between timed and typical bus helpers each waited
  25.036 s behind one deliberately stalled load. Changing only the two wait constants in the
  isolated process to 1 s gave 1.001 s each, still one loader. Both trials returned no bus network
  and recovered after release. A short wait can drop real bus options, so do not ship a blind
  timeout reduction. Use one deadline across retries and fallback, tell riders if service is
  incomplete and offer a retry when loading finishes. The 25 s wait is per helper invocation.
  [QA observed](https://github.com/adityaya2507/NYC-Transit/pull/3#issuecomment-8127210970)
  two Bellerose trips at 28.8 and 33.6 s. The other two unnamed slow cases need their inputs.
- **Repeated searches.** Pelham Bay Park to South Ferry at Wednesday 08:00 took 2.930 s
  arrive-by (14 RAPTOR calls, 2.465 s inside them) versus 0.635 s departing then (5 calls).
  Sunday 21:29 took 0.570 versus 0.146 s. These are proxies for the reported 29 s journey.
  Nine binary-search probes precede the optional-search timer. Station-only endpoints skip
  the bus wait. Do not attribute the 29 s to bus loading without a trace.

An isolated request-local experiment retained the last feasible binary-search result and reused
it only for the same departure and options object in that request. Across the first 12 sampled
arrive-by inputs, alternating order, calls fell from 191 to 179, median time from 1445 to 1352 ms,
total from 16.237 to 14.659 s. All 12 full serialized answers matched. The first pair includes
cold caches and one case got slightly slower. The reliable gain is one fewer search per case.
Keep the result local to the same network, starts, goals and options, discard after use and test
ferry fallback, expanded windows and near-budget alternative selection before adoption. No
cross-request journey cache. Account 2 owns the runtime changes.

## Routing and recovery

Wednesday 08:00 Bellerose to Clark St included Q43/F/2 ($3, 339 m walking) alongside
Q43/J/A ($3, 691 m) and LIRR/LIRR/3 ($16.50, 1453 m). Sunday 21:29 included Q43/F/N
($3, 736 m) and a $13 rail alternative with 1786 m walking. A 30-minute access-walk promotion
threshold does not cover every expensive rail lead. Preserve actual fastest times and explicit
preferences. A missing F/2 option at another time needs the specific input and service date.

Fresh process peak RSS went from 43732 to 62208 KiB after subway loading and 103796 KiB
after loading 9346 bus patterns in 0.323 s. High-water marks do not measure retained heap.
The local load succeeded. A stuck load can outlive a request and overlap its replacement.
The reported health timeout and restart cannot be tied to memory exhaustion from these data.
Compare uptime, loader age, worker exit reason and memory at the same instant before concluding.
Use Account 2's deployment evidence for readiness. Do not send concurrent production probes.

## Reproduce from the repository root

Use a disposable environment without hosted database settings or provider keys.

```sh
export TIMETABLE_DOWNLOAD=0 PYTHONHASHSEED=0
python manage.py shell -c 'exec(open("docs/cx49/bench.py").read())' > /tmp/cx49-results.jsonl
python docs/cx49/summary.py < /tmp/cx49-results.jsonl
python manage.py shell -c 'exec(open("docs/cx49/profile_cases.py").read())'
python manage.py shell -c 'exec(open("docs/cx49/wait_probe.py").read())'
python manage.py shell -c 'exec(open("docs/cx49/reuse.py").read())'
```

The scripts change no runtime defaults. Rollback consists of reverting the evidence commit.
