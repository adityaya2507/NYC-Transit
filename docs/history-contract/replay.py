"""CX-42. Exercise reliability responses in a separate process with in-memory fixtures."""
import json
import os
import socket
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from time import process_time_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PATH = "/api/reliability/"
NOW = datetime(2026, 12, 20, 17, tzinfo=timezone.utc)
PAIRS = 5


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def exercise(fold):
    import django
    from django.conf import settings

    settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    django.setup()
    from django.db import connection
    from django.test import RequestFactory
    from django.test.utils import CaptureQueriesContext
    from django.urls import resolve
    from myapp import reliability
    from myapp.models import StatusSnapshot

    with connection.schema_editor() as editor:
        editor.create_model(StatusSnapshot)
    view = resolve(PATH).func
    factory = RequestFactory()

    def read(at, **params):
        request = factory.get(PATH, params)
        with patch.object(reliability.timezone, "now", return_value=at):
            with CaptureQueriesContext(connection) as queries:
                start = process_time_ns()
                response = view(request)
                elapsed = (process_time_ns() - start) / 1e6
        check(response.status_code == 200, "HTTP status")
        return json.loads(response.content), len(queries), elapsed

    if fold:
        transition = (11, 1, 5, 6)
    else:
        transition = (3, 8, 6, 7)
    month, day, first, second = transition
    at = datetime(2026, month, day, second + 1, tzinfo=timezone.utc)
    StatusSnapshot.objects.bulk_create([
        StatusSnapshot(taken_at=at.replace(hour=h, minute=m),
                       statuses={"A": "Delays" if h == first else "Good Service"})
        for h in (first, second) for m in (0, 5, 10)
    ])
    daily = read(at, route="a", days=1, bucket="day")[0]["series"]
    check(len(daily) == 1 and daily[0]["n"] == 6 and daily[0]["line"] == 0.5, "Daily share")
    points = read(at, route="a", days=1, bucket="hour")[0]["series"]
    print("hourly", [(p["t"], p["n"], p["line"]) for p in points], flush=True)
    expected = [(at.replace(hour=first), 3, 1.0), (at.replace(hour=second), 3, 0.0)]
    actual = [(datetime.fromisoformat(p["t"]).astimezone(timezone.utc), p["n"], p["line"])
              for p in points]
    check(actual == expected, "Each physical hour must retain its samples and line share")
    if fold:
        return

    # The March fixture is outside every December query window.
    check(read(NOW)[0]["snapshots"] == 0, "Empty range")
    StatusSnapshot.objects.bulk_create((
        StatusSnapshot(taken_at=NOW - timedelta(hours=i),
                       statuses={"A": "Delays" if i % 4 == 0 else "Good Service", "F": "Good Service"})
        for i in range(90 * 24 + 2)
    ), batch_size=250)
    for days, variants in ((1, ("0", "-1")), (30, (None, "invalid")), (90, ("91", "9999"))):
        canonical = dict(days=days, route="A")
        cold, warm = [], []
        for _ in range(PAIRS):
            reliability._invalidate_history()
            baseline, sql, ms = read(NOW, **canonical)
            cold_sql = sql
            check(sql <= 2 and baseline["days"] == days, "Cold query or range")
            check(baseline["snapshots"] == days * 24 + 1, "Inclusive lower bound")
            cold.append(ms)
            repeat, sql, ms = read(NOW, **canonical)
            check(sql < cold_sql and repeat == baseline, "Warm query or response")
            warm_sql = sql
            warm.append(ms)
        for value in variants:
            params = {} if value is None else {"days": value}
            result, sql, _ = read(NOW, route="a", bucket="unknown", **params)
            check(result == baseline and sql <= 1, "Equivalent input or cache key")
        print(days, "days", baseline["snapshots"], "snapshots, median CPU ms cold/warm",
              round(median(cold), 3), round(median(warm), 3), "SQL cold/warm", cold_sql, warm_sql)


if __name__ == "__main__":
    if "--child" in sys.argv:
        with patch.object(socket.socket, "connect", side_effect=AssertionError("network disabled")):
            exercise("--fold" in sys.argv)
    else:
        env = dict(PATH=os.environ["PATH"], PYTHONPATH=str(ROOT), TIMETABLE_DOWNLOAD="0",
                   DJANGO_SETTINGS_MODULE="nyctransit.settings")
        result = subprocess.run([sys.executable, __file__, "--child", *sys.argv[1:]],
                                env=env, cwd=ROOT, timeout=90)
        sys.exit(result.returncode)
