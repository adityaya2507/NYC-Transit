# Database recovery and migration safety

## Repeatable local check

On Linux, use an unprivileged account with PostgreSQL 16 client and server binaries on PATH, the pinned test requirements, and an isolated test checkout. Unset database URLs and all service credentials before starting Django. Run:

```sh
NYC_RECOVERY_DRILL=1 python manage.py test myapp.test_recovery
```

The opt-in test creates a fresh socket-only PostgreSQL cluster in a private temporary directory. It migrates a synthetic database, inserts two owners with separate favorites and inert devices plus a daily counter, takes a custom-format logical dump, restores to a different empty database in one transaction, and checks migration state, ownership, counter uniqueness and user sequence advancement. It requests shutdown even after startup errors and preserves the first failure if cleanup also fails. Check for a remaining process if shutdown fails. The restored copy receives a new user before the original is checked again. No source URL is accepted. The normal suite skips this test when the flag is absent.

A passing drill demonstrates compatibility of this schema and fixture with local logical restore. It cannot establish production recovery time, actual backup availability, complete data integrity or availability of paid recovery features.

## Before a production change

1. The authorized operator records the current application commit, schema migrations, approved maintenance window, write-freeze strategy, acceptable data loss and downtime. Confirm an existing, accessible and restorable backup within those limits. Stop if unavailable. Do not activate paid recovery or provision an instance.
2. Inspect the migration plan and generated SQL against an isolated copy. Pay particular attention to exclusive locks, large updates, constraints on existing rows, sequence changes and irreversible operations. Test old and new readers during rollout. Prefer an additive change followed by a separate backfill and later removal.
3. Record backup time, source identity, PostgreSQL version, retention and verification result in restricted operational records. Store backups only in approved encrypted storage with restricted access. Never attach a dump, connection string, device record or rider data to a PR or CI artifact.
4. Treat migration 0005 as a one-time data copy. Its reverse is a no-op. Do not reuse it as a restore procedure or point a rehearsal at the old database. Reconcile actual ownership, not only matching primary keys.

## Recovery under incident authorization

1. Stop writes and scheduled writers under the approved incident plan. Preserve the original database and the last known good revision. Record the last accepted write and bound any gap since the backup.
2. Prefer application rollback if the existing schema remains compatible and data is intact. Otherwise restore a verified, trusted backup into an approved empty isolated target. Never restore over the source. Use matching PostgreSQL tools and fail on the first restore error. Review role mappings and grants separately before cutover.
3. Compare aggregate counts per table, check foreign keys and unique constraints, verify sequence advancement with synthetic writes, check migration state, and exercise signed-in data isolation with authorized test accounts. Keep outbound push and feed tasks disabled throughout verification. Reject stale observations as live data.
4. Obtain the repository-required approvals before any switch. Verify a database probe, read paths and one authorized synthetic write. Enable writers in stages while watching errors, locks and duplicate notifications. Preserve the original for rollback. If writes reached both databases, reconcile them before switching back.
5. Record elapsed downtime and actual data loss privately, confirm access restrictions and retention, and schedule a follow-up rehearsal. No credential handling or production recovery is authorized by this document.
