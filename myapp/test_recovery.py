"""Opt-in PostgreSQL recovery drill. Creates its own socket-only cluster."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import skipUnless
from unittest.mock import Mock

from django.test import SimpleTestCase


TIMEOUT = 120
SEED = """
from django.contrib.auth import get_user_model
from myapp.models import Favorite, PushSubscription, DailyCount
for name, route in (("first", "A"), ("second", "B")):
    u = get_user_model().objects.create_user(username=name)
    Favorite.objects.create(user=u, kind="route", name=route)
    PushSubscription.objects.create(user=u, endpoint=f"https://example.invalid/{name}", last_statuses={route:"Delays"})
DailyCount.objects.create(day='2026-12-23', name='trip_ok', count=17)
"""
CHECK = """
from django.contrib.auth import get_user_model
from myapp.models import Favorite, PushSubscription, DailyCount
from django.db import IntegrityError, transaction
assert get_user_model().objects.count() == 2
assert Favorite.objects.count() == PushSubscription.objects.count() == 2
assert DailyCount.objects.count() == 1
for name, route in (("first", "A"), ("second", "B")):
    u = get_user_model().objects.get(username=name)
    assert Favorite.objects.get(user=u).name == route
    device = PushSubscription.objects.get(user=u)
    assert device.endpoint == f"https://example.invalid/{name}"
    assert device.last_statuses == {route:"Delays"}
counter = DailyCount.objects.get(name='trip_ok')
assert counter.count == 17
"""
RESTORED_ONLY = CHECK + """
try:
    with transaction.atomic():
        DailyCount.objects.create(day=counter.day, name=counter.name)
except IntegrityError:
    pass
else:
    raise AssertionError('Lost uniqueness constraint')
assert get_user_model().objects.create_user(username='after').pk > u.pk
"""


def run_cluster(run, tmp, data, drill):
    stop = ("pg_ctl", "-D", data, "-m", "fast", "stop")
    try:
        run("pg_ctl", "-D", data, "-l", str(Path(tmp) / "server.log"),
            "-o", f"-k {tmp} -c listen_addresses=''", "start")
        drill()
    except BaseException as original:
        # A timed-out pg_ctl can leave a working server. Never mask the first failure.
        try:
            run(*stop)
        except Exception as cleanup:
            original.add_note(f"PostgreSQL cleanup also failed: {type(cleanup).__name__}")
        raise
    else:
        run(*stop)


class ClusterCleanupTests(SimpleTestCase):
    def test_start_timeout_attempts_shutdown_and_preserves_error(self):
        timeout = subprocess.TimeoutExpired("pg_ctl", TIMEOUT)
        run = Mock(side_effect=[timeout, OSError("stop failed")])
        drill = Mock()
        with self.assertRaises(subprocess.TimeoutExpired) as caught:
            run_cluster(run, "/tmp/fixture", "data", drill)
        self.assertIs(caught.exception, timeout)
        self.assertEqual(run.call_args.args[-1], "stop")
        drill.assert_not_called()


@skipUnless(os.environ.get("NYC_RECOVERY_DRILL") == "1", "Local PostgreSQL tools required")
class RecoveryDrill(SimpleTestCase):
    def test_restore_to_new_database(self):
        with TemporaryDirectory(dir="/tmp") as tmp:
            data = str(Path(tmp) / "data")
            archive = str(Path(tmp) / "fixture.dump")
            # No inherited credentials, service selectors or database URLs.
            env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH") if k in os.environ}
            env.update(HOME=tmp, PGHOST=tmp, PGUSER="drill", TIMETABLE_DOWNLOAD="0")

            def run(*args, db=None):
                settings = dict(env)
                if db:
                    settings["DATABASE_URL"] = f"postgresql://drill@/{db}?host={tmp}"
                subprocess.run(args, env=settings, check=True, timeout=TIMEOUT,
                               cwd=Path(__file__).resolve().parents[1], stdout=subprocess.DEVNULL)

            manage = (sys.executable, "manage.py")
            run("initdb", "-D", data, "-U", "drill", "--auth-local=trust", "--auth-host=reject")

            def drill():
                run("createdb", "source_fixture")
                run(*manage, "migrate", "--noinput", db="source_fixture")
                run(*manage, "shell", "-c", SEED, db="source_fixture")
                run("pg_dump", "-Fc", "-f", archive, "source_fixture")
                run("createdb", "restored_fixture")
                run("pg_restore", "--exit-on-error", "--single-transaction",
                    "--no-owner", "--no-privileges", "-d", "restored_fixture", archive)
                run(*manage, "migrate", "--check", db="restored_fixture")
                run(*manage, "shell", "-c", RESTORED_ONLY, db="restored_fixture")
                # Recheck the original after writing only to the restored copy.
                run(*manage, "shell", "-c", CHECK, db="source_fixture")

            run_cluster(run, tmp, data, drill)
