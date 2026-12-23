"""Opt-in PostgreSQL recovery drill. Creates its own socket-only cluster."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from unittest import skipUnless

from django.test import SimpleTestCase


TIMEOUT = 120
SEED = """
from django.contrib.auth import get_user_model
from myapp.models import Favorite, PushSubscription, DailyCount
u = get_user_model().objects.create_user(username='fixture')
Favorite.objects.create(user=u, kind='route', name='A')
PushSubscription.objects.create(user=u, endpoint='https://example.invalid/test', last_statuses={'A':'Delays'})
DailyCount.objects.create(day='2026-12-23', name='trip_ok', count=17)
"""
CHECK = """
from django.contrib.auth import get_user_model
from myapp.models import Favorite, PushSubscription, DailyCount
from django.db import IntegrityError, transaction
u = get_user_model().objects.get(username='fixture')
assert Favorite.objects.get(user=u).name == 'A'
assert PushSubscription.objects.get(user=u).last_statuses == {'A':'Delays'}
counter = DailyCount.objects.get(name='trip_ok')
assert counter.count == 17
try:
    with transaction.atomic():
        DailyCount.objects.create(day=counter.day, name=counter.name)
except IntegrityError:
    pass
else:
    raise AssertionError('Lost uniqueness constraint')
assert get_user_model().objects.create_user(username='after').pk > u.pk
"""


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
            run("pg_ctl", "-D", data, "-l", str(Path(tmp) / "server.log"),
                "-o", f"-k {tmp} -c listen_addresses=''", "start")
            try:
                run("createdb", "source_fixture")
                run(*manage, "migrate", "--noinput", db="source_fixture")
                run(*manage, "shell", "-c", SEED, db="source_fixture")
                run("pg_dump", "-Fc", "-f", archive, "source_fixture")
                run("createdb", "restored_fixture")
                run("pg_restore", "--exit-on-error", "--single-transaction",
                    "--no-owner", "--no-privileges", "-d", "restored_fixture", archive)
                run(*manage, "migrate", "--check", db="restored_fixture")
                run(*manage, "shell", "-c", CHECK, db="restored_fixture")
            finally:
                run("pg_ctl", "-D", data, "-m", "fast", "stop")
