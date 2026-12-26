"""Exercise notification retry checkpoints in fresh interpreters. No provider I/O."""
import os
import socket
import subprocess
import sys
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import process_time_ns
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
PHASES = ("fail-page", "interrupt", "resume", "unchanged")


class StopBeforeSend(Exception):
    pass


def check(ok, label):
    if not ok:
        raise AssertionError(label)


def worker(phase):
    import django
    from django.conf import settings

    settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3",
                                    "NAME": Path.cwd() / "fixture.sqlite3"}}
    django.setup()
    from django.contrib.auth import get_user_model
    from django.db import connection
    from myapp import push

    User = get_user_model()
    Device = push.PushSubscription
    Favorite = push.Favorite
    page = push.SUBSCRIPTION_BATCH_SIZE
    size = page * 2 + 3
    half = page // 2
    order = list(range(size, 0, -1))
    failed = order[page:2 * page]
    routes = ("A", "F", "G", "R")

    def route(pk):
        return routes[((pk - 1) // 2) % len(routes)]

    if phase == "fail-page":
        with connection.schema_editor() as editor:
            for model in (User, Favorite, Device):
                editor.create_model(model)
        users = User.objects.bulk_create([User(username=f"owner{i}") for i in range((size + 1) // 2)])
        Favorite.objects.bulk_create([
            Favorite(user=user, kind=Favorite.ROUTE, name=route(i * 2 + 1))
            for i, user in enumerate(users)
        ])
        Device.objects.bulk_create([
            Device(pk=i, user=users[(i - 1) // 2], endpoint=f"https://example.invalid/{i}",
                   last_statuses={route(i): push.GOOD_SERVICE})
            for i in range(1, size + 1)
        ])

    # Expected attempted devices and outstanding deliveries after this process.
    expected, pending = {
        "fail-page": (order, failed),
        "interrupt": (failed[:half], failed[half:]),
        "resume": (failed[half:], []),
        "unchanged": ([], []),
    }[phase]
    attempts = []
    sql = Counter()
    outstanding = set(pending)

    def count(execute, statement, params, many, context):
        sql[statement.split()[0].upper()] += 1
        return execute(statement, params, many, context)

    def deliver(device, message):
        if phase == "interrupt" and len(attempts) == half:
            raise StopBeforeSend
        check(message["url"] == f"/lines/?route={route(device.pk)}", "wrong route")
        attempts.append(device.pk)
        if phase == "fail-page" and page < len(attempts) <= 2 * page:
            return push.FAILED
        return push.SENT

    statuses = {r: {"status": "Delays"} for r in routes}
    successes = len(expected) - (page if phase == "fail-page" else 0)
    with (patch.object(push, "is_enabled", return_value=True),
          patch.object(push, "send", new=deliver),
          patch.object(push, "headlines", return_value={}),
          connection.execute_wrapper(count)):
        start = process_time_ns()
        try:
            sent = push.notify_changes(statuses)
        except StopBeforeSend:
            check(phase == "interrupt", "unexpected stop")
        else:
            check(phase != "interrupt" and sent == successes, "unexpected sent count")
        ms = (process_time_ns() - start) / 1e6
    check(attempts == expected, "skipped, repeated or out-of-order device")
    check(sql["SELECT"] <= 6 and sql["UPDATE"] == successes, "query budget")
    records = list(Device.objects.all())
    check(len(records) == size, "device count")
    for device in records:
        pending_send = device.pk in outstanding
        status = push.GOOD_SERVICE if pending_send else "Delays"
        check(device.last_statuses == {route(device.pk): status}, "status checkpoint")
        check((device.last_sent_at is None) == pending_send, "time checkpoint")
    print(phase, "attempts", len(attempts), "pending", len(pending), "SQL", dict(sql),
          "CPU ms", round(ms, 2))


if __name__ == "__main__":
    if len(sys.argv) == 1:
        with TemporaryDirectory() as work:
            env = dict(PATH=os.environ["PATH"], PYTHONPATH=str(ROOT), TIMETABLE_DOWNLOAD="0",
                       DJANGO_SETTINGS_MODULE="nyctransit.settings", FIXTURE_DIR=work)
            for phase in PHASES:
                subprocess.run([sys.executable, str(Path(__file__).resolve()), phase],
                               cwd=work, env=env, timeout=60, check=True)
    else:
        check(sys.argv[1] in PHASES and Path.cwd() == Path(os.environ["FIXTURE_DIR"]), "fixture path")
        with patch.object(socket.socket, "connect", side_effect=AssertionError("network disabled")):
            worker(sys.argv[1])
