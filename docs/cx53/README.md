# CX-53 · Recovery after a stalled query or failed cache fill

On f6e69a6, all 20 deliberately slow reads finished on a healthy, established local connection. The existing connect and TCP settings do not set a statement deadline. A transaction-local 250 ms limit cancelled all 20 matching reads with SQLSTATE 57014. After every transaction the same PostgreSQL session answered SELECT 1 and its original timeout was restored.

[BUG-94](../BUGS.md) covers stalls during connection setup separately. The query measurements here begin after PostgreSQL accepts the session.

| 20 cycles per condition | Read p50 / p95 ms | Next SELECT p50 / p95 ms | Client CPU p50 ms per cycle |
| --- | ---: | ---: | ---: |
| Default, 11 s sleep | 11011.587 / 11013.773 | 0.224 / 0.357 | 8.003 |
| Local statement deadline | 250.805 / 285.947 | 0.253 / 2.786 | 0.741 |

The second condition **cancels work**. It is a failure and recovery experiment. A successful read still needs to finish before its deadline. The 250 ms setting is deliberately short to exercise rollback. Do not adopt it as a global timeout. A production change would need measured endpoint budgets, independent review, explicit cancellation handling and a check that no partial write or retry storm can occur.

The client peaked at 46,872 KiB in both groups. PostgreSQL 16.2 ran in a new local cluster with TCP listening disabled. No app tables were needed. This tests a responsive server executing a slow statement. It cannot measure network blackholes, Neon pool waits, cold starts or provider failures. It does not establish a cause of production stalls.

## Cache and worker regression checks

240 of 240 Django cases passed with SQLite, 20 cycles across 12 existing tests. Times include test code and fixtures. The runner peaked at 215,908 KiB across the full process. High-water RSS is cumulative and cannot attribute a leak to one test.

| Test | p50 ms | p95 ms | Process CPU p50 ms |
| --- | ---: | ---: | ---: |
| `cold_then_warm_and_external_writer_expiry` | 1.997 | 2.495 | 1.999 |
| `bounds_evict_oldest_without_truncating_oversize_results` | 1.873 | 2.006 | 1.872 |
| `overlapping_reads` | 3.160 | 4.268 | 3.077 |
| `timed_out_waiter_reads_without_publishing` | 1.552 | 1.710 | 1.532 |
| `distinct_failed_windows_release_every_entry` | 7.160 | 31.480 | 7.072 |
| `cold_fill_racing_commit` | 3.207 | 4.290 | 3.206 |
| `rollback_cannot_publish` | 2.817 | 3.447 | 2.816 |
| `a_thread_that_cannot_start_gives_the_reservation_back` | 2.827 | 6.803 | 2.675 |
| `a_stale_copy_is_refreshed_by_one_download_in_the_background` | 2.961 | 7.355 | 3.129 |
| `concurrent_calls_start_one_download_even_before_the_thread_runs` | 0.728 | 0.817 | 0.729 |
| `a_thread_that_cannot_start_is_recorded_then_retried_after_the_cooldown` | 495.740 | 605.065 | 427.120 |
| `loading_ends_after_a_timeout` | 1.232 | 1.801 | 1.233 |

## Reproduce

Run from the repository root on Linux with the project's virtual environment and PostgreSQL tools on PATH. The evidence used Python 3.12.14 and Django 6.1.2. The routing replay shared the two-CPU machine during parts of this experiment. Run as an unprivileged user. The PostgreSQL probe creates a private temporary directory, starts only its own cluster, and stops it on exit. Allow about four minutes. The runner rejects hosted database settings. Use only successful runs, since a timing row by itself does not indicate a passing test.

```sh
out=$(mktemp -d)
env -i PATH="$PATH" PYTHONPATH="$PWD" DJANGO_SECRET_KEY=offline python docs/cx53/repeat.py > "$out/tests.jsonl" &&
env -i PATH="$PATH" PYTHONPATH="$PWD" DJANGO_SECRET_KEY=offline python docs/cx53/stall.py > "$out/db.jsonl" &&
python docs/cx53/report.py "$out/tests.jsonl" "$out/db.jsonl"
```

Reports use the median and nearest-rank p95. Client CPU excludes the database process. Revert the evidence files to remove these tools. No application settings, migrations, jobs or deployment steps change.
