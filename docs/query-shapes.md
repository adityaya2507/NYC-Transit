# CX-20 · Offline staff query diagnostics

The two reads in `metrics_page` have different costs. On this local fixture,
fetching 600 daily counters took longer than fetching 50 recent feedback
items in all three runs. Both used existing indexes. These results give
no reason to add an index or enable request logging.

## Reproduce

Use a non-root Linux account with local PostgreSQL tools (`initdb`, `pg_ctl`
and `postgres`) on PATH, Django dependencies installed and a local checkout
without service credentials. From the repository root run

```sh
DATABASE_URL='' OLD_DATABASE_URL='' TIMETABLE_DOWNLOAD=0 CX20_POSTGRES=1 \
  python manage.py test myapp.test_query_shapes
```

The opt-in test starts a fresh socket-only cluster under a temporary
directory, creates two tables with the Django schema editor, runs ANALYZE
after seeding, and stops the cluster. The child receives a minimal environment
and a generated local database URL. No provider requests or existing database
are required. Without the flag, CI exercises the plan filter and timer,
including exception propagation, and skips the PostgreSQL drill.

## Method and output

- `metrics.daily` selects the latest 30 days of 365 days with 20 counters
  per day. `metrics.recent` selects the latest 50 of 5,000 synthetic feedback
  rows with distinct timestamps. These mirror the querysets in
  `myapp/feedback.py`. Recheck the filters, ordering and limit if that view changes.
- The fingerprint is a fixed operation label and a tree of allowlisted
  EXPLAIN node types. Unknown node types become `other`. No SQL, predicates,
  arguments, index names, messages or user identifiers enter the report.
  EXPLAIN ANALYZE executes each synthetic SELECT once outside the timed loop.
- Each run makes 31 pairs of ordinary and instrumented reads, alternating
  which comes first. Cloning the queryset prevents reuse of evaluated results.
  Each read must return the same ordered IDs and row count. Each instrumented
  read must issue exactly one statement.
- `plain_us` and `timed_us` measure wall time through ORM materialization.
  The latter includes installing and removing the execution wrapper.
  `execute_us` measures only the wrapped execute call. It excludes subsequent
  fetching and model creation. `paired_delta_us` is the median of individual
  paired differences. Separate column medians need not differ by that amount.

## Results on PostgreSQL 16.2

Three fresh clusters, based on 13c4940. Times are median microseconds per read.
Each row covers 31 instrumented calls and 31 uninstrumented calls.

| Operation | Run | Plain | Timed | Execute only | Paired difference |
|---|---:|---:|---:|---:|---:|
| Daily | 1 | 3,724 | 3,530 | 1,071 | −64 |
| Daily | 2 | 4,879 | 5,089 | 1,495 | +256 |
| Daily | 3 | 6,750 | 6,901 | 2,176 | +603 |
| Recent | 1 | 1,101 | 1,228 | 529 | +60 |
| Recent | 2 | 1,592 | 1,929 | 939 | +208 |
| Recent | 3 | 3,635 | 3,366 | 1,919 | −129 |

Every daily plan used an incremental sort over an index scan. Recent feedback
used a limit over an index scan. The sign of the timing difference varied
across runs. Scheduling noise and warm buffers preclude a stable overhead
estimate or a speedup claim. No timing or planner choice is a CI gate.

This measures two synthetic reads only. It excludes template rendering,
the grouped feedback totals, production traffic and Neon network latency.
The wrapper and plan filter exist solely in the test module. Verify through
CI and local replay. A reviewed revert removes the drill without changing
application code, database schema or production operations.
