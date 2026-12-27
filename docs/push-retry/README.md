# CX-44 · Push retry across process restarts

Run `python docs/push-retry/replay.py` from the repository root with test
dependencies installed. The parent creates a private temporary SQLite fixture
and runs four fresh Python interpreters in sequence. Each worker blocks socket
connections and replaces the provider, enablement check and headline lookup.
Only synthetic .invalid endpoints are used.

## Results at e95e6ca

The 502 owners each save one of four lines. All but one have two devices.
A single change from good service to delays applies to all 1,003 devices.
The first process returns FAILED for all of page two but continues to the tail.
The second process stops before attempting the next send after 250 successes.
The third resumes and the fourth repeats the unchanged input.

| Process | Attempts | Successes | Remaining | SELECT | UPDATE | CPU ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Failed middle page | 1003 | 503 | 500 | 6 | 503 | 408.37 |
| Interrupted retry | 250 | 250 | 250 | 4 | 250 | 240.16 |
| Resume | 250 | 250 | 0 | 6 | 250 | 213.00 |
| Unchanged | 0 | 0 | 0 | 6 | 0 | 52.57 |

The replay checks device IDs in order, message route, stored status and send
timestamp presence. Every device had one simulated success. Each full pass
used two reads per page, including the unchanged pass. The budget permits
at most six reads and requires one update per success. In a separate negative
control, replacing the device save with a no-op tripped the query budget.

These are sequential phases of existing behavior, with no runtime change.
Single-run process CPU excludes fixture creation, startup and verification.
It cannot predict provider throughput or PostgreSQL latency. The test holds
device lists for verification, so its memory use does not measure worker memory.

The interruption happens **between** deliveries after completed saves. This
does not test a crash after provider acceptance but before a save, concurrent
workers, subscription changes or exactly-once guarantees. Keep CX-24 separate
with Muse. No deployment or migration is required. Revert the drill through
review if necessary.

## CX-45 · When the provider accepts before the checkpoint

Run both commands in separate temporary environments created by the script.

    python docs/push-retry/replay.py
    python docs/push-retry/replay.py --before-save

At 7464023 both commands passed their expected outcomes. Each worker records
the synthetic device IDs accepted by the provider mock in a temporary receipt
file separate from SQLite. The final worker checks the exact set and count of
accepted IDs, including the identity of any repeated device.

| Stop in retry process | Retry acceptances | Saved updates | Sends on resume | Total acceptances | Distinct devices |
| --- | ---: | ---: | ---: | ---: | ---: |
| After save, before next send | 250 | 250 | 250 | 1,003 | 1,003 |
| After acceptance, before save | 250 | 249 | 251 | 1,004 | 1,003 |

Both runs used 6, 4, 6 and 6 SELECTs across the four phases. Neither made
another attempt on the final unchanged pass. Only the second run retried
the accepted device whose update was interrupted. The extra acceptance is
a **reproduced limitation**, not a desired delivery guarantee. If retry
semantics change, review this expectation with Muse before updating it.

The second mode raises a controlled exception immediately before executing
the checkpoint UPDATE. It records mock receipts after catching that exception,
then starts a new interpreter. It does not kill a process or contact a provider.
Provider acceptance does not establish whether a notification appeared on a
device. No production frequency, user impact or cross-worker claim follows.
Saving first would instead risk missing an alert if delivery failed. This
experiment changes no delivery policy. Roll back the drill by reviewed revert.

## CX-46 · Overlapping workers

Run `python docs/push-retry/overlap.py` with project test dependencies on
Python 3.12. Each arm uses a separate temporary SQLite database with one
synthetic user, eight devices and one changed route. Two interpreters share
the database within each arm. The transport is mocked and sockets are blocked.

At 51941fa the two jobs produced the following totals, excluding setup and
the final verification process.

| Schedule | SELECT | UPDATE | Mock acceptances | Distinct devices | Extra acceptances |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sequential | 4 | 8 | 8 | 8 | 0 |
| Both pages read before either save | 4 | 16 | 16 | 8 | 8 |

The sequential control also starts a nested check at the first send. The
process-local lock excludes it before any additional query. In the second
arm each interpreter waits at its first mock send for the other to arrive.
Both have already read the same pending page. Each accepts every device
once. Both final verification processes see saved checkpoints and send
nothing, so checking final state alone would miss the repeated work.

This test characterizes an existing limitation. A pass means the expected
repeat distribution was reproduced. If the runtime owners introduce
cross-process exclusion, revise the synchronization and expectations
together. A worker excluded before reaching the mock would time out here.
Keep a single sender during any worker expansion until independent review
of overlap and crash recovery. No change to worker configuration is included.

The forced ordering establishes possibility only. It cannot measure real
overlap frequency, PostgreSQL behavior, delivery to phones or provider
deduplication. No runtime change, migration or deployment is needed.
Revert this drill through review if required.
