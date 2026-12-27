# CX-05 and CX-06 launch checks

Run from the repository root in a clean, disposable environment with test requirements.
Use PostgreSQL 16.2 listening only on a private Unix socket. The local role must be
able to create the Django test database. Never point this at a shared instance.

```sh
# socket_dir is the absolute path to the disposable cluster's socket directory.
env -i PATH="$PATH" PYTHONPATH="$PWD/docs/cache-races" TIMETABLE_DOWNLOAD=0 \
  DATABASE_URL="postgresql://probe@/postgres?host=${socket_dir:?}" \
  python manage.py test cache_races
```

This opt-in module deliberately sits outside normal test discovery. It exits
nonzero on a4f9415. Two checks passed and three alert assertions failed.
The alert tests restore the normal cache TTL by hiding the test command
from all_alerts. They do not mock database writes or use a provider.

## CX-05

Three cold/warm pairs, eight synchronized connections, 2,016 snapshots of
25 routes, one seven-day window. On both 13c4940 and a4f9415 each cold
burst made eight queries and returned eight distinct lists. Each warm burst
made zero queries and returned one shared list. Values matched within each
burst. Cold counts are observations because thread scheduling can vary.
A fix should coalesce identical misses without serializing unrelated windows,
release waiters after exceptions and preserve the generation guard on writes.

## CX-06

| Interleaving | Expected next read | Observed on a4f9415 |
| --- | --- | --- |
| Sequential replacement after a warm hit | replacement | replacement |
| Materialize initial rows, commit replacement, then publish initial rows | replacement | initial |
| Another connection fills from committed rows during outer transaction, then writer commits | replacement | initial |
| Read temporary rows inside a transaction, then roll back | initial | temporary |

The second case deterministically inserts the commit at the read boundary.
It reproduces the earlier 13c4940 result. The third uses a separate reader
connection. The fourth shows why invalidation on commit alone is insufficient.
Require transaction-local reads to bypass shared publication, and reject fills
that predate invalidation. These probes cover one process only. Keep the alerts
endpoint unchanged until the owner reviews a fix and all four cases pass.
