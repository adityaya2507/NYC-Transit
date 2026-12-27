# CX-41 · PostgreSQL write consistency

From a trusted checkout run `python docs/consistency-drill/replay.py` as
a non-root user with the project dependencies and local PostgreSQL tools
on PATH. The launcher creates a new temporary cluster, disables TCP,
and uses a private Unix socket. The application child receives only the
local drill URL, temporary home and socket, tool paths and download flag.
No user-supplied database URL, old database, device or external provider
is needed. All rows, including those used for delete tests, are synthetic.

## What the assertions cover

Each wave connects eight threads to eight different PostgreSQL sessions
and synchronizes them before writing. A five-second lock timeout bounds
contention. Each worker closes its own connection on exit.

1. Eight attempts to save the same station for one owner must produce one
   winner and seven violations of the station-specific unique constraint.
2. Eight owners each save a different account's copy of the same station,
   then compete for one synthetic endpoint. Only the winning owner's
   favorite and device can commit. The seven other transactions must fail
   on the endpoint unique constraint and roll back the preceding insert.
3. Each account starts with another favorite and device. Workers update or
   delete those rows, add a station and increment the same daily counter.
   Odd-numbered workers raise an exception after their last write. Compare
   every owner's resulting station IDs, names, endpoints and languages with
   the expected state, including the two winners from the earlier waves.

The counter starts at zero. The first two winners add one each. Committed
workers in the last wave add 1, 3, 5 and 7. The result must be 18. A
separate existing test covers concurrent first creation of a counter.

## Local results

Three fresh PostgreSQL 16.2 clusters at bdeb68d, based on 7f30e04. All
three completed with the expected states and counter 18. The three waves
and checks took 0.359, 0.280 and 0.282 seconds respectively, excluding
cluster startup, migrations and user creation. These are correctness
runs, not throughput or latency targets. Temporary controls added one
unexpected increment or moved a committed station to another owner.
The counter and account assertions respectively rejected both changes.

The drill exercises ORM constraints and explicit transaction boundaries
with the real counter helper. It does not assert that production handlers
group those writes in one transaction. Authentication, access control,
endpoint ownership policy, browser state and actual push delivery require
separate review. The barrier synchronizes starts without guaranteeing a
specific lock order. No runtime or migration change is proposed.
Verify by local replay and remove through a reviewed revert if necessary.
