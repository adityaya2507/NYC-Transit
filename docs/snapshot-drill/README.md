# CX-38 · Offline schedule and feed retention

Run `python docs/snapshot-drill/replay.py` on Linux from a checkout with
the Django dependencies installed. The launcher starts a fresh process
with local settings and timetable downloads disabled. Socket connections
are blocked and the feed transport is replaced with a local fixture.
No database, web server, external feed or hosting change is required.

## Workload

Cycle 0 establishes the first loaded state. Each cycle installs the bundled
2017 timetable fixture anew and looks up seven consecutive service days.
Ten times per cycle the synthetic clock advances beyond the stale limit.
A provider timeout must leave the expired snapshot unavailable, then a
successful refresh must return 100 parsed trips at the new timestamp.
One queued read is cancelled behind a busy worker and another read must
succeed after release. This tests cancellation before execution only.

After each forced collection, weak references must show a single timetable
and one marker owned by the current feed dictionary. The test also checks
the day cache bound, outstanding refreshes and feed key counts. A new
reference to an individual nested row would not necessarily retain its
parent. RSS measures the process, including interpreter and allocator
overhead. It is sampled after collection, not at peak allocation.

## Measurements

Three independent processes at 2b612e0, based on af65b6a. Resident memory
in KiB from /proc/self/status. The last two runs produced identical samples.

| Cycle | Run 1 | Run 2 | Run 3 |
|---:|---:|---:|---:|
| 0 | 76264 | 75984 | 75984 |
| 10 | 95944 | 95584 | 95584 |
| 20 | 92512 | 92108 | 92108 |
| 30 | 92548 | 92164 | 92164 |
| 40 | 92568 | 92192 | 92192 |
| 50 | 92620 | 92224 | 92224 |

Resident memory rose about 19 MiB in the first ten replacements. From
cycle 20 to 50 it increased by 108–116 KiB. No superseded parent snapshot
survived collection. Two temporary negative controls deliberately kept
old timetables or old feed dictionaries alive. Both triggered the retention
assertion. Neither control is in the shipped drill.

This short stress test cannot establish long-term memory safety or a
production capacity limit. It uses one feed key, serial replacements,
synthetic timeouts and one worker. It does not model concurrent readers
holding old snapshots, active network cancellation or real provider delays.
No runtime optimization or RSS threshold is justified by these results.
Verify by isolated replay. A reviewed revert removes the diagnostic without
any deployment, schema change or production recovery step.
