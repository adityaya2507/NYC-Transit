# CX-37 · PostgreSQL migration rehearsal

Run `python docs/migration-drill/replay.py` from the repository root as a
non-root user with the application dependencies and local PostgreSQL
tools on PATH. The launcher uses a temporary cluster, no TCP listener,
and three private databases. It passes only local connection settings,
tool paths and a temporary home to children. It does not accept a target
URL or load a source database for 0005. No hosting or provider calls.

## What it checks

- Fresh application of the migration graph and upgrades from myapp 0002
  with the auth migrations applied. The drill stops if the app leaf changes.
- Four favorites per synthetic account. The first 1 Av spelling maps to
  station 119. The alternate spelling retains its legacy key. The unknown
  station and route keep their original values. Ordered IDs of the owners,
  names, kinds and station associations are compared for every row.
- The existing alert keeps its periods and gets an empty stops list.
- All application index definitions must match the fresh database.
  The test also checks validity and readiness, the two conditional
  uniqueness predicates, and selected dashboard, history and push indexes.
  This does not prove that every workload has an optimal index.

## Three local runs

PostgreSQL 16.2, base 4cf10e2. Each run starts a new cluster. Timings
cover MigrationExecutor.migrate, excluding startup, fixture setup and
verification. Statement counts are Django execute calls inside that step.
A fresh install does more schema work than either upgrade.

| Starting point | Favorites | Calls | Run 1 s | Run 2 s | Run 3 s |
|---|---:|---:|---:|---:|---:|
| Empty | 0 | 103 | 0.5282 | 0.7636 | 0.5573 |
| 0002, 10 accounts | 40 | 70 | 0.3574 | 0.3681 | 0.4749 |
| 0002, 200 accounts | 800 | 640 | 0.7378 | 1.5290 | 1.1646 |

All nine databases reached the expected leaf with the same 18 application
indexes. The 190 extra accounts added 570 calls. In 0003, both recognized
spellings trigger a duplicate check and the first row triggers an update.
Avoid repeating that per-row pattern in future bulk backfills. This
measurement does not justify editing an already applied migration.

## Lock and rollback limits

0003 changes constraints and adds a column before associating favorites in
the same migration. PostgreSQL can retain exclusive DDL locks through
the backfill. The drill runs without competing traffic and measures no
production lock duration. Before any authorized real upgrade, rehearse on
representative synthetic volumes, check lock wait and statement budgets,
verify a restorable backup and schedule an appropriate write pause.

The drill inspects the six-step reverse plan to 0002 without executing it.
Reversible Django operations do not guarantee data preservation. Reversing
0008 would drop feedback and count tables, 0005 has a no-op reverse, and
0003 would discard station identifiers. Do not use this as a downgrade
procedure. The old database copy, real credentials and production are
outside scope. Revert the drill files through review to remove this tooling.
