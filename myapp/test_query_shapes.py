"""CX-20. Offline staff-read diagnostics. No application logging hooks."""
import json
import os
import subprocess
import sys
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from unittest import skipUnless

from django.db import connection
from django.test import SimpleTestCase

from .models import DailyCount, Feedback
from .test_recovery import TIMEOUT, run_cluster

DAYS = 365
EVENTS = 20
WINDOW = 30
RECENT = 50
REPORTS = 5000
PAIRS = 31
NODE_TYPES = {"Limit", "Sort", "Seq Scan", "Index Scan", "Index Only Scan",
              "Bitmap Heap Scan", "Bitmap Index Scan", "Incremental Sort", "Gather", "Gather Merge"}


def plan_shape(node):
    # Never copy fields such as Filter, Index Cond, relation names or predicates.
    kind = node.get("Node Type")
    return [kind if kind in NODE_TYPES else "other",
            [plan_shape(child) for child in node.get("Plans", ())]]


class Timer:
    def __init__(self):
        self.calls = self.elapsed = 0

    def __call__(self, execute, sql, params, many, context):
        start = perf_counter_ns()
        try:
            return execute(sql, params, many, context)
        finally:
            self.elapsed += perf_counter_ns() - start
            self.calls += 1


def measure(query, expected_rows):
    # A fresh clone per read prevents QuerySet result caching from hiding work.
    plan = json.loads(query.explain(format="json", analyze=True, buffers=True))[0]["Plan"]
    if plan["Actual Rows"] != expected_rows:
        raise AssertionError("Unexpected plan cardinality")
    expected = [row.pk for row in query.all()]
    plain, timed, execution = [], [], []
    for trial in range(PAIRS):
        for instrument in (trial % 2, 1 - trial % 2):
            clone = query.all()
            timer = Timer()
            start = perf_counter_ns()
            if instrument:
                with connection.execute_wrapper(timer):
                    rows = list(clone)
            else:
                rows = list(clone)
            duration = perf_counter_ns() - start
            if [row.pk for row in rows] != expected or len(rows) != expected_rows:
                raise AssertionError("Read changed under instrumentation")
            if instrument:
                if timer.calls != 1:
                    raise AssertionError("Expected one statement")
                execution.append(timer.elapsed)
                timed.append(duration)
            else:
                plain.append(duration)
    return dict(shape=plan_shape(plan), rows=expected_rows, calls=len(execution),
                plain_us=median(plain) / 1000, timed_us=median(timed) / 1000,
                execute_us=median(execution) / 1000,
                paired_delta_us=median(b - a for a, b in zip(plain, timed)) / 1000)


def _probe():
    db = connection.settings_dict
    socket = os.environ.get("PGHOST", "")
    if (not socket.startswith("/tmp/") or db["HOST"] or db["USER"] != "drill"
            or db["OPTIONS"].get("host") != socket or db["NAME"] != "postgres"):
        raise AssertionError("Expected the private drill socket")
    with connection.schema_editor() as editor:
        editor.create_model(DailyCount)
        editor.create_model(Feedback)
    today = date(2026, 1, 1)
    DailyCount.objects.bulk_create(
        DailyCount(day=today - timedelta(days=i), name=f"event{j}", count=j)
        for i in range(DAYS) for j in range(EVENTS)
    )
    Feedback.objects.bulk_create(Feedback(kind="route", message="fixture" * 100)
                                 for _ in range(REPORTS))
    with connection.cursor() as cursor:
        # Give the LIMIT a deterministic order even on a coarse host clock.
        cursor.execute("UPDATE myapp_feedback SET created_at = "
                       "TIMESTAMPTZ '2026-01-01 00:00:00+00' + id * INTERVAL '1 second'")
        cursor.execute("ANALYZE myapp_dailycount, myapp_feedback")
    # Match metrics_page's ordering and slice. Only these fixed labels leave the drill.
    counts = DailyCount.objects.filter(day__gte=today - timedelta(days=WINDOW - 1))
    print(json.dumps({
        "metrics.daily": measure(counts, WINDOW * EVENTS),
        "metrics.recent": measure(Feedback.objects.all()[:RECENT], RECENT),
    }))


class QueryShapeTests(SimpleTestCase):
    def test_only_known_node_types_survive(self):
        plan = {"Node Type": "Sort", "Sort Key": ["private"], "Plans": [
            {"Node Type": "Index Scan", "Index Cond": "private", "Index Name": "private"},
            {"Node Type": "private", "Filter": "private"}]}
        self.assertEqual(plan_shape(plan), ["Sort", [["Index Scan", []], ["other", []]]])

    def test_timer_forwards_calls_and_keeps_only_numbers_even_on_failure(self):
        timer = Timer()

        def execute(sql, params, many, context):
            self.assertEqual((sql, params, many, context), ("fixture", ["value"], False, {}))
            if timer.calls:
                raise ValueError("fixture")
            return 42

        self.assertEqual(timer(execute, "fixture", ["value"], False, {}), 42)
        with self.assertRaises(ValueError):
            timer(execute, "fixture", ["value"], False, {})
        self.assertEqual(vars(timer), {"calls": 2, "elapsed": timer.elapsed})
        self.assertIsInstance(timer.elapsed, int)

    @skipUnless(os.environ.get("CX20_POSTGRES") == "1", "Opt-in PostgreSQL plan drill")
    def test_synthetic_plans(self):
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
                    "from myapp.test_query_shapes import _probe; _probe()")

            run("initdb", "-D", data, "-U", "drill", "--auth-local=trust", "--auth-host=reject")
            run_cluster(run, tmp, data, drill)
