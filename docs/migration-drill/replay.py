"""Run from the repository with local PostgreSQL tools. No target URL accepted."""
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
TIMEOUT = 120
SIZES = (0, 10, 200)
OLD = ("myapp", "0002_alert_periods")
LATEST = ("myapp", "0008_feedback_and_counts")


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def probe(size):
    from django.conf import settings
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    db = connection.settings_dict
    socket = os.environ["PGHOST"]
    check(set(settings.DATABASES) == {"default"} and socket.startswith("/tmp/")
          and db["OPTIONS"].get("host") == socket and not db["HOST"]
          and db["NAME"] == f"fixture{size}" and db["USER"] == "drill", "Unexpected database")
    executor = MigrationExecutor(connection)
    targets = executor.loader.graph.leaf_nodes()
    check(executor.loader.graph.leaf_nodes("myapp") == [LATEST], "Review new migration before replay")
    if size:
        state = executor.migrate([OLD, ("auth", "0012_alter_user_first_name_max_length")])
        User = state.apps.get_model("auth", "User")
        Favorite = state.apps.get_model("myapp", "Favorite")
        users = User.objects.bulk_create([User(username=f"fixture{i}") for i in range(size)])
        Favorite.objects.bulk_create([
            Favorite(user=u, kind=kind, name=name) for u in users
            for kind, name in (("station", "1 Av"), ("station", "1 AV"),
                               ("station", "Fixture Unknown"), ("route", "A"))
        ])
        state.apps.get_model("myapp", "ServiceAlert").objects.create(
            alert_id="fixture", header="fixture", periods=[[10, 20]])
        executor = MigrationExecutor(connection)

    statements = 0

    def count(execute, sql, params, many, context):
        nonlocal statements
        statements += 1
        return execute(sql, params, many, context)

    with connection.execute_wrapper(count):
        started = perf_counter()
        current = executor.migrate(targets)
        elapsed = perf_counter() - started
    check(not MigrationExecutor(connection).migration_plan(targets), "Unapplied migrations")
    Favorite = current.apps.get_model("myapp", "Favorite")
    check(Favorite.objects.count() == 4 * size, "Favorite count changed")
    if size:
        rows = Favorite.objects.order_by("id").values_list("user_id", "kind", "name", "station_id")
        expected = [(u.pk, kind, name, sid) for u in users for kind, name, sid in (
            ("station", "1 Av", "119"), ("station", "1 AV", None),
            ("station", "Fixture Unknown", None), ("route", "A", None))]
        check(list(rows) == expected, "Owner, ordering, legacy name or association changed")
        alert = current.apps.get_model("myapp", "ServiceAlert").objects.get(alert_id="fixture")
        check(alert.periods == [[10, 20]] and alert.stops == [], "Alert migration mismatch")

    with connection.cursor() as cursor:
        cursor.execute("""
            SELECT indexname, indexdef FROM pg_indexes
            WHERE schemaname = 'public' AND tablename LIKE 'myapp_%'
            ORDER BY indexname
        """)
        indexes = dict(cursor.fetchall())
        cursor.execute("""
            SELECT count(*) FROM pg_index i JOIN pg_class t ON t.oid = i.indrelid
            WHERE t.relname LIKE 'myapp_%' AND (NOT i.indisvalid OR NOT i.indisready)
        """)
        check(cursor.fetchone()[0] == 0, "Unusable application index")
    for name, predicate in (("favorite_station_unique", "station_id IS NOT NULL"),
                            ("favorite_legacy_unique", "station_id IS NULL")):
        check("UNIQUE INDEX" in indexes[name] and predicate in indexes[name], "Favorite constraint mismatch")
    for table, fields in (("dailycount", "day, name"), ("feedback", "created_at"),
                          ("statussnapshot", "taken_at"), ("pushsubscription", "user_id")):
        check(any(f"public.myapp_{table} " in line and f"({fields})" in line
                  for line in indexes.values()), "Missing expected index")
    print(f"users={size} statements={statements} seconds={elapsed:.4f} indexes={len(indexes)}", flush=True)
    # Keep definitions inside the private temporary directory for exact comparisons.
    baseline = Path(socket) / "fresh.json"
    if size:
        check(indexes == json.loads(baseline.read_text()), "Fresh and upgraded index definitions differ")
    else:
        baseline.write_text(json.dumps(indexes))
    rollback = MigrationExecutor(connection).migration_plan([OLD])
    check(all(backwards and all(op.reversible for op in migration.operations)
              for migration, backwards in rollback)
          and len(rollback) == 6, "Unexpected reverse plan")


def run():
    with TemporaryDirectory(dir="/tmp") as tmp:
        data = str(Path(tmp) / "data")
        env = {k: os.environ[k] for k in ("PATH", "LD_LIBRARY_PATH") if k in os.environ}
        env.update(HOME=tmp, PGHOST=tmp, PGUSER="drill", TIMETABLE_DOWNLOAD="0")

        def command(*args):
            subprocess.run(args, env=env, cwd=ROOT, timeout=TIMEOUT, check=True)

        command("initdb", "-D", data, "-U", "drill", "--auth-local=trust", "--auth-host=reject")
        try:
            command("pg_ctl", "-D", data, "-l", str(Path(tmp) / "server.log"),
                    "-o", f"-k {tmp} -c listen_addresses=''", "start")
            for size in SIZES:
                command("createdb", f"fixture{size}")
                env["DATABASE_URL"] = f"postgresql://drill@/fixture{size}?host={tmp}"
                command(sys.executable, "manage.py", "shell", "-c",
                        f"import runpy; runpy.run_path('docs/migration-drill/replay.py')['probe']({size})")
        finally:
            if Path(data, "postmaster.pid").exists():
                command("pg_ctl", "-D", data, "-m", "fast", "stop")


if __name__ == "__main__":
    run()
