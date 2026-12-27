"""Compare sequential and overlapping notification checks on one synthetic page."""
import os
import socket
import subprocess
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from replay import ROOT, check

IDS = range(1, 9)


def worker(role):
    import django
    from django.conf import settings

    settings.DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3",
                                      "NAME": Path.cwd() / "test.sqlite3"}}
    django.setup()
    from django.contrib.auth import get_user_model
    from django.db import connection
    from myapp import push

    Device = push.PushSubscription
    if role == "setup":
        User = get_user_model()
        with connection.schema_editor() as editor:
            for model in (User, push.Favorite, Device):
                editor.create_model(model)
        user = User.objects.create(username="fixture")
        push.Favorite.objects.create(user=user, kind=push.Favorite.ROUTE, name="A")
        for pk in IDS:
            Device.objects.create(pk=pk, user=user, endpoint=f"https://example.invalid/{pk}",
                                  last_statuses={"A": push.GOOD_SERVICE})
        return

    accepted = []
    sql = Counter()

    def count(execute, statement, params, many, context):
        sql[statement.split()[0].upper()] += 1
        return execute(statement, params, many, context)

    statuses = {"A": {"status": "Delays"}}

    def deliver(device, message):
        if not accepted and role == "first":
            check(push.notify_changes(statuses) == 0, "process lock did not exclude nested job")
        if not accepted and role in ("left", "right"):
            # Both workers must have read the pending page before either saves.
            Path(role).touch()
            peer = Path("right" if role == "left" else "left")
            deadline = time.monotonic() + 10
            while not peer.exists():
                check(time.monotonic() < deadline, "peer did not reach first send")
                time.sleep(0.01)
        check(message["url"] == "/lines/?route=A", "wrong route")
        accepted.append(device.pk)
        return push.SENT

    with (patch.object(push, "is_enabled", return_value=True),
          patch.object(push, "send", new=deliver),
          patch.object(push, "headlines", return_value={}),
          connection.execute_wrapper(count)):
        result = push.notify_changes(statuses)
    check(result == len(accepted) == sql["UPDATE"], "save or count mismatch")
    check(sql["SELECT"] == 2, "page query budget")
    check(len(set(accepted)) == result, "duplicate inside worker")
    if role == "verify":
        check(not accepted, "unexpected follow-up send")
        check(Device.objects.filter(last_sent_at__isnull=False,
                                    last_statuses={"A": "Delays"}).count() == len(IDS), "checkpoint")
    print(role, "accepted", result, "reads", sql["SELECT"], "updates", sql["UPDATE"])
    Path(role + ".ids").write_text(" ".join(map(str, accepted)))


def compare(overlap):
    with TemporaryDirectory() as work:
        env = dict(PATH=os.environ["PATH"], PYTHONPATH=str(ROOT), TIMETABLE_DOWNLOAD="0",
                   DJANGO_SETTINGS_MODULE="nyctransit.settings", FIXTURE_DIR=work)

        def run(role):
            subprocess.run([sys.executable, str(Path(__file__).resolve()), role],
                           cwd=work, env=env, timeout=30, check=True)

        run("setup")
        if overlap:
            roles = ("left", "right")
            with ThreadPoolExecutor(max_workers=2) as pool:
                list(pool.map(run, roles))
        else:
            roles = ("first", "second")
            for role in roles:
                run(role)
        run("verify")
        counts = Counter(int(pk) for role in roles
                         for pk in Path(work, role + ".ids").read_text().split())
        print(roles, "unique", len(counts), "repeated", counts.total() - len(counts), flush=True)
        check(counts == Counter({pk: 2 if overlap else 1 for pk in IDS}), "acceptance distribution")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        compare(False)
        compare(True)
    else:
        check(sys.argv[1] in ("setup", "first", "second", "left", "right", "verify"), "role")
        check(Path.cwd() == Path(os.environ["FIXTURE_DIR"]), "fixture directory")
        with patch.object(socket.socket, "connect", side_effect=AssertionError("network disabled")):
            worker(sys.argv[1])
