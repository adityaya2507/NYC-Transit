"""Offline CX-17 regression checks. See README.md for baseline and candidate runs."""
import argparse
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from threading import Barrier, BrokenBarrierError, Event, local
from unittest.mock import patch


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def rendezvous(gate):
    # A fixed implementation can serialize the claim, so the first caller must
    # be able to finish even when the second cannot reach this point.
    try:
        gate.wait(timeout=1)
    except BrokenBarrierError:
        pass


def exercise(database, strict):
    import django
    from django.conf import settings
    settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": database}}
    django.setup()
    from django.db import connection, connections
    from django.db.models import QuerySet
    from myapp import views, reliability
    from myapp.models import StatusSnapshot

    with connection.schema_editor() as schema:
        schema.create_model(StatusSnapshot)

    def worker(fn):
        try:
            return fn()
        finally:
            connections.close_all()

    failures = []
    now = 10000
    statuses = {"A": {"status": "Good Service"}}
    with ThreadPoolExecutor(2) as pool, patch.object(views, "time") as clock, \
            patch.object(views, "sync_alerts") as sync, patch.object(views, "route_statuses", return_value=statuses), \
            patch.object(views.push, "check_soon") as push, patch.object(views, "ServiceAlert") as alerts:
        alerts.objects.exists.return_value = False
        with patch.object(reliability, "record") as record:
            def counts():
                return sync.call_count, record.call_count, push.call_count

            def reset(last=None):
                views._last_attempt, views._last_warning = last, None
                for mock in (sync, record, push):
                    mock.reset_mock(side_effect=True)
                clock.monotonic.side_effect = None
                clock.monotonic.return_value = now

            for state, last in (("cold", None), ("expired", now - views.CACHE_SECONDS)):
                reset(last)
                gate, calls = Barrier(2), local()

                def read_clock():
                    calls.n = getattr(calls, "n", 0) + 1
                    if calls.n == (1 if last is None else 2):
                        rendezvous(gate)
                    return now

                clock.monotonic.side_effect = read_clock
                jobs = [pool.submit(worker, views.refresh_if_stale) for _ in range(2)]
                for job in jobs:
                    check(job.result(timeout=5) is None, "unexpected refresh warning")
                print(state, "sync/history/push checks", counts())
                check(counts() in ((1, 1, 1), (2, 2, 2)), "unbalanced refresh")
                if counts() != (1, 1, 1):
                    failures.append(state)

            reset()
            started, release = Event(), Event()

            def slow_sync():
                started.set()
                check(release.wait(5), "leader stranded")

            sync.side_effect = slow_sync
            leader = pool.submit(worker, views.refresh_if_stale)
            try:
                check(started.wait(3), "missing leader")
                follower = pool.submit(worker, views.refresh_if_stale)
                check(follower.result(timeout=2) is None, "unexpected follower warning")
            finally:
                release.set()
            check(leader.result(timeout=3) is None and counts() == (1, 1, 1), "slow refresh")
            print("slow leader: follower returned before release")

            reset()
            sync.side_effect = [OSError("fixture"), None]
            warning = views.refresh_if_stale()
            clock.monotonic.return_value = now + views.CACHE_SECONDS - 1
            check(warning and views.refresh_if_stale() == warning and counts() == (1, 0, 0), "failure cooldown")
            clock.monotonic.return_value += 1
            check(views.refresh_if_stale() is None and counts() == (2, 1, 1), "retry at expiry")
            print("failed sync: no downstream calls, one successful retry at expiry")

        # Independent downstream check. Pause after the real SELECT, before
        # either connection can INSERT. No mocked writes or network calls.
        stamp = datetime(2026, 12, 31, 12, tzinfo=timezone.utc)
        first, gate = QuerySet.first, Barrier(2)

        def read_latest(qs):
            row = first(qs)
            if qs.model is StatusSnapshot:
                rendezvous(gate)
            return row

        def save():
            return reliability.record(statuses, now=stamp, headways={})

        with patch.object(QuerySet, "first", read_latest):
            jobs = [pool.submit(worker, save) for _ in range(2)]
            writes = sum(job.result(timeout=8) for job in jobs)
        rows = StatusSnapshot.objects.count()
        print("simultaneous snapshot rows", rows)
        check(rows == writes and rows in (1, 2), "unexpected snapshot count")
        check(not save() and StatusSnapshot.objects.count() == rows, "sequential retry wrote a row")
        if rows != 1:
            failures.append("snapshot")
    connections.close_all()
    if failures:
        print("Duplicate work observed:", ", ".join(failures))
    return int(strict and bool(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--require-dedup", action="store_true")
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--child", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.child:
        with tempfile.TemporaryDirectory() as temp, \
                patch.object(socket.socket, "connect", side_effect=AssertionError("offline")), \
                patch.object(socket, "getaddrinfo", side_effect=AssertionError("offline")):
            sys.exit(exercise(str(Path(temp) / "history.sqlite3"), args.require_dedup))
    repo = args.repo.resolve()
    env = dict(PATH=os.environ["PATH"], PYTHONPATH=str(repo), DJANGO_SETTINGS_MODULE="nyctransit.settings",
               TIMETABLE_DOWNLOAD="0", DJANGO_SECRET_KEY="offline")
    cmd = [sys.executable, str(Path(__file__).resolve()), "--child"]
    if args.require_dedup:
        cmd.append("--require-dedup")
    sys.exit(subprocess.run(cmd, cwd=repo, env=env, timeout=30).returncode)
