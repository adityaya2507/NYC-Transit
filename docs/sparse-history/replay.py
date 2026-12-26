"""Compare the same line observations with and without other lines filling gaps."""
import json
import os
import socket
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
START = datetime(2026, 12, 15, 15, tzinfo=timezone.utc)


def expect(actual, expected, label):
    if actual != expected:
        raise AssertionError(f"{label}: {actual!r} != {expected!r}")


def replay(require_parity):
    import django
    from django.conf import settings

    settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}
    django.setup()
    from django.db import connection
    from django.test import RequestFactory
    from django.urls import resolve
    from myapp import reliability
    from myapp.models import StatusSnapshot

    with connection.schema_editor() as editor:
        editor.create_model(StatusSnapshot)
    path = "/api/reliability/"
    view = resolve(path).func
    factory = RequestFactory()

    # Non-overlapping one-day queries avoid deleting or rewriting any rows.
    def measure(start, minutes, fill, recovery):
        observations = {0: "Delays", minutes: "Delays"}
        if recovery:
            observations[5] = "Good Service"
        times = range(0, minutes + 1, 5) if fill else sorted(observations)
        for minute in times:
            statuses = {"F": "Good Service"}
            if minute in observations:
                statuses["A"] = observations[minute]
            written = reliability.record(
                {key: {"status": value} for key, value in statuses.items()},
                now=start + timedelta(minutes=minute), headways={},
            )
            expect(written, True, "fixture snapshot")

        def read(**params):
            response = view(factory.get(path, {"days": 1, **params}))
            expect(response.status_code, 200, "HTTP status")
            return json.loads(response.content)

        with patch.object(reliability.timezone, "now", return_value=start + timedelta(hours=4)):
            detail = read(route="A")
            network = read()
        line = detail["lines"]["A"]
        expect(line, network["lines"]["A"], "line and network views")
        expect(line["samples"], len(observations), "line sample count")
        expect(line["disruptions"], len(detail["episodes"]), "episode count")
        return line["disruptions"], line["disruption_minutes_max"]

    failures = []
    start = START
    for minutes, recovery, expected in [
        (25, False, (1, 30)), (30, False, (1, 35)), (25, True, (2, 5)),
        (35, False, (2, 5)), (120, False, (2, 5)),
    ]:
        control = measure(start, minutes, False, recovery)
        filled = measure(start + timedelta(days=2), minutes, True, recovery)
        start += timedelta(days=4)
        print(minutes, "recovery" if recovery else "gap", "control", control, "with F", filled, flush=True)
        expect(control, expected, "control")
        if minutes <= 30 or require_parity:
            if control != filled:
                failures.append(minutes)
    expect(failures, [], "F-only samples changed A disruption statistics at gaps (minutes)")


if __name__ == "__main__":
    if "--child" in sys.argv:
        with patch.object(socket.socket, "connect", side_effect=AssertionError("network disabled")):
            replay("--require-parity" in sys.argv)
    else:
        env = dict(PATH=os.environ["PATH"], PYTHONPATH=str(ROOT), TIMETABLE_DOWNLOAD="0",
                   DJANGO_SETTINGS_MODULE="nyctransit.settings")
        sys.exit(subprocess.run([sys.executable, __file__, "--child", *sys.argv[1:]],
                                cwd=ROOT, env=env, timeout=45).returncode)
