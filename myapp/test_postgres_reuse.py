"""Opt-in connection lifecycle regression on a private PostgreSQL socket."""
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
import time
from unittest import skipUnless

from django.db import OperationalError, close_old_connections, connection, connections, transaction
from django.test import SimpleTestCase

from .test_recovery import TIMEOUT, run_cluster

WORKERS = 4
TRANSACTIONS = 10
BARRIER_TIMEOUT = 10
CLEANUP_SECONDS = 3
POLL_SECONDS = 0.05


def _transaction_pid():
    close_old_connections()
    with transaction.atomic(), connection.cursor() as cursor:
        cursor.execute("SELECT pg_backend_pid()")
        return cursor.fetchone()[0]


def _batch(reuse):
    ready = Barrier(WORKERS, timeout=BARRIER_TIMEOUT)

    def worker(_):
        pids = set()
        try:
            for i in range(TRANSACTIONS):
                pids.add(_transaction_pid())
                if i == 0:
                    ready.wait()
                if not reuse:
                    connection.close()
            return pids
        finally:
            connections.close_all()

    with ThreadPoolExecutor(WORKERS) as pool:
        return set().union(*pool.map(worker, range(WORKERS)))


def _wait_for_cleanup():
    deadline = time.monotonic() + CLEANUP_SECONDS
    while True:
        with connection.cursor() as cursor:
            cursor.execute("SELECT count(*) FROM pg_stat_activity "
                           "WHERE datname = current_database() AND pid <> pg_backend_pid()")
            if cursor.fetchone()[0] == 0:
                return
        if time.monotonic() >= deadline:
            raise AssertionError("Worker sessions survived cleanup")
        time.sleep(POLL_SECONDS)


def _probe():
    # Only called by the isolated child, after loading the normal Django settings.
    db = connection.settings_dict
    if (not os.environ.get("PGHOST", "").startswith("/tmp/") or db["HOST"]
            or db["OPTIONS"].get("host") != os.environ["PGHOST"] or db["USER"] != "drill"):
        raise AssertionError("Expected the drill socket")
    if not db["CONN_HEALTH_CHECKS"] or db["CONN_MAX_AGE"] != 600:
        raise AssertionError("Recheck the intended connection settings")
    try:
        for reuse in (False, True, True, False):
            started = time.perf_counter()
            pids = _batch(reuse)
            elapsed = time.perf_counter() - started
            expected = WORKERS if reuse else WORKERS * TRANSACTIONS
            print(f"reuse={reuse} backends={len(pids)} elapsed_ms={elapsed*1000:.1f}")
            if len(pids) != expected:
                raise AssertionError(f"Expected {expected} worker sessions")
            _wait_for_cleanup()

        old = _transaction_pid()
        connection.connection.close()  # simulate a disconnected idle session
        if _transaction_pid() == old:
            raise AssertionError("Expected a new backend after disconnection")
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute("SET LOCAL statement_timeout = '50ms'")
                cursor.execute("SELECT pg_sleep(1)")
        except OperationalError as exc:
            if getattr(exc.__cause__, "sqlstate", None) != "57014":
                raise
        else:
            raise AssertionError("Expected statement timeout")
        _transaction_pid()  # must still be usable after rollback
    finally:
        connections.close_all()


@skipUnless(os.environ.get("CX34_POSTGRES") == "1", "Opt-in local PostgreSQL drill")
class PostgresReuseTests(SimpleTestCase):
    def test_worker_sessions_reconnect_and_release(self):
        with TemporaryDirectory(dir="/tmp") as tmp:
            data = str(Path(tmp) / "data")
            env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH") if k in os.environ}
            env.update(HOME=tmp, PGHOST=tmp, PGUSER="drill", TIMETABLE_DOWNLOAD="0")

            def run(*args):
                subprocess.run(args, env=env, check=True, timeout=TIMEOUT,
                               cwd=Path(__file__).resolve().parents[1])

            def drill():
                env["DATABASE_URL"] = f"postgresql://drill@/postgres?host={tmp}"
                run(sys.executable, "manage.py", "shell", "-c",
                    "from myapp.test_postgres_reuse import _probe; _probe()")

            run("initdb", "-D", data, "-U", "drill", "--auth-local=trust", "--auth-host=reject")
            run_cluster(run, tmp, data, drill)
