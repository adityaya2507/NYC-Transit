"""R16. Only synthetic users in a disposable, local PostgreSQL cluster."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Barrier
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
WORKERS = 8
TIMEOUT = 90
DAY = date(2026, 12, 26)
EVENT = "trip_ok"


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


class RollbackProbe(Exception):
    pass


def exercise():
    from django.conf import settings
    from django.contrib.auth import get_user_model
    from django.db import IntegrityError, connection, connections, transaction
    from myapp.daily_counters import increment_daily_count
    from myapp.models import DailyCount, Favorite, PushSubscription

    db = connection.settings_dict
    check(set(settings.DATABASES) == {"default"} and db["USER"] == "drill"
          and not db["HOST"] and db["NAME"] == "postgres"
          and os.environ["PGHOST"].startswith("/tmp/")
          and db["OPTIONS"].get("host") == os.environ["PGHOST"], "Expected private drill socket")
    users = get_user_model().objects.bulk_create([
        get_user_model()(username=f"fixture{i}") for i in range(WORKERS)])
    ids = [user.pk for user in users]

    def save(uid, station):
        Favorite.objects.create(user_id=uid, kind="station", name="fixture", station_id=station)

    def device(uid, key):
        PushSubscription.objects.create(user_id=uid, endpoint=f"https://example.invalid/{key}")

    def parallel(operation, constraint=None):
        gate = Barrier(WORKERS, timeout=15)

        def worker(i):
            try:
                with transaction.atomic():
                    with connection.cursor() as cursor:
                        cursor.execute("SET LOCAL lock_timeout = '5s'")
                        cursor.execute("SELECT pg_backend_pid()")
                        pid = cursor.fetchone()[0]
                    gate.wait()
                    operation(i)
                return pid, "committed"
            except IntegrityError as exc:
                if (constraint is None or getattr(exc.__cause__, "sqlstate", None) != "23505"
                        or exc.__cause__.diag.constraint_name != constraint):
                    raise
                return pid, "duplicate"
            except RollbackProbe:
                return pid, "rollback"
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=WORKERS) as pool:
            result = list(pool.map(worker, range(WORKERS)))
        check(len({pid for pid, _ in result}) == WORKERS, "Expected independent sessions")
        return [state for _, state in result]

    def competing_station(i):
        save(ids[0], "119")
        increment_daily_count(DAY, EVENT)

    def competing_device(i):
        # Earlier writes must roll back for every loser of the endpoint race.
        save(ids[i], "450")
        device(ids[i], "shared")
        increment_daily_count(DAY, EVENT)

    started = perf_counter()
    for operation, constraint in ((competing_station, "favorite_station_unique"),
                                  (competing_device, "myapp_pushsubscription_endpoint_key")):
        outcomes = parallel(operation, constraint)
        check(outcomes.count("committed") == 1 and outcomes.count("duplicate") == WORKERS - 1,
              "Expected one database winner")
    winner = PushSubscription.objects.get().user_id
    check(Favorite.objects.get(station_id="119").user_id == ids[0], "Station owner changed")
    check(Favorite.objects.get(station_id="450").user_id == winner, "Losing write survived")
    check(DailyCount.objects.get().count == 2, "Unexpected race total")

    for i, uid in enumerate(ids):
        save(uid, "394")
        device(uid, f"device{i}")

    def mixed(i):
        uid = ids[i]
        saved = Favorite.objects.filter(user_id=uid, station_id="394")
        subscribed = PushSubscription.objects.filter(user_id=uid, endpoint=f"https://example.invalid/device{i}")
        if i % 4 < 2:
            check(saved.update(name="changed") == subscribed.update(lang="es") == 1, "Update missed")
        else:
            check(saved.delete()[0] == subscribed.delete()[0] == 1, "Delete missed")
        save(uid, "307")
        increment_daily_count(DAY, EVENT, i + 1)
        if i % 2:
            raise RollbackProbe

    outcomes = parallel(mixed)
    check(outcomes == ["committed", "rollback"] * (WORKERS // 2), "Wrong transaction outcomes")
    expected = sum(i + 1 for i in range(0, WORKERS, 2)) + 2
    check(DailyCount.objects.get().count == expected, "Rolled-back increment leaked")
    for i, uid in enumerate(ids):
        saved = dict(Favorite.objects.filter(user_id=uid).values_list("station_id", "name"))
        devices = dict(PushSubscription.objects.filter(user_id=uid).values_list("endpoint", "lang"))
        expected_saved, expected_devices = {}, {}
        if uid == ids[0]:
            expected_saved["119"] = "fixture"
        if uid == winner:
            expected_saved["450"] = "fixture"
            expected_devices["https://example.invalid/shared"] = "en"
        if i % 4 != 2:
            expected_saved["394"] = "fixture" if i % 2 else "changed"
            expected_devices[f"https://example.invalid/device{i}"] = "en" if i % 2 else "es"
        if not i % 2:
            expected_saved["307"] = "fixture"
        check(saved == expected_saved and devices == expected_devices, "Unexpected account state")
    print(f"workers={WORKERS} counter={expected} elapsed_s={perf_counter()-started:.3f}")


def main():
    with TemporaryDirectory(dir="/tmp") as tmp:
        data = str(Path(tmp) / "data")
        env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH") if k in os.environ}
        env.update(HOME=tmp, PGHOST=tmp, PGUSER="drill", TIMETABLE_DOWNLOAD="0")

        def run(*args):
            subprocess.run(args, cwd=ROOT, env=env, timeout=TIMEOUT, check=True)

        run("initdb", "-D", data, "-U", "drill", "--auth-local=trust", "--auth-host=reject")
        try:
            run("pg_ctl", "-D", data, "-l", str(Path(tmp) / "server.log"),
                "-o", f"-k {tmp} -c listen_addresses=''", "start")
            env["DATABASE_URL"] = f"postgresql://drill@/postgres?host={tmp}"
            run(sys.executable, "manage.py", "migrate", "--noinput", "-v", "0")
            run(sys.executable, "manage.py", "shell", "-c",
                "import runpy; runpy.run_path('docs/consistency-drill/replay.py')['exercise']()")
        finally:
            if Path(data, "postmaster.pid").exists():
                run("pg_ctl", "-D", data, "-m", "fast", "stop")


if __name__ == "__main__":
    main()
