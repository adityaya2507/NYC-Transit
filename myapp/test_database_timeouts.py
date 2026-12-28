"""BUG-94: a database that accepts a connection and never answers must not hold a request for long.

Runs settings.py in a new process, since the test run itself uses SQLite. No network: the "database" is a local
socket that stays silent."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys

from django.test import SimpleTestCase

ROOT = Path(__file__).resolve().parent.parent
LIMIT_SECONDS = 30  # psycopg's own limit is 130; ours is 5, plus slack for a busy CI machine
SHOW_OPTIONS = "import json, django; django.setup(); from django.conf import settings; " \
               "print(json.dumps(settings.DATABASES['default'].get('OPTIONS', {})))"
CONNECT = "import json, time, django; django.setup(); from myapp.views import database_health; " \
          "t = time.monotonic(); r = database_health(); print(json.dumps([r['ok'], r['error'], time.monotonic() - t]))"


def run(code, url):
    env = {**os.environ, "DJANGO_SETTINGS_MODULE": "nyctransit.settings", "DATABASE_URL": url, "DJANGO_DEBUG": "1"}
    env.pop("OLD_DATABASE_URL", None)
    done = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True,
                          timeout=LIMIT_SECONDS, check=True)
    return json.loads(done.stdout.strip().splitlines()[-1])


class DatabaseTimeoutTests(SimpleTestCase):
    def test_a_silent_database_fails_within_seconds(self):
        with socket.create_server(("127.0.0.1", 0)) as silent:  # the kernel accepts; nothing ever replies
            port = silent.getsockname()[1]
            ok, error, seconds = run(CONNECT, f"postgresql://u:p@127.0.0.1:{port}/d?sslmode=require")
        self.assertFalse(ok)
        self.assertTrue(error)
        self.assertLess(seconds, 15)

    def test_the_address_keeps_its_own_options(self):
        options = run(SHOW_OPTIONS, "postgresql://u:p@db.example/d?sslmode=require&connect_timeout=9")
        self.assertEqual(options["sslmode"], "require")
        self.assertEqual(int(options["connect_timeout"]), 9)
        self.assertEqual(options["tcp_user_timeout"], 10_000)

    def test_sqlite_gets_no_postgres_options(self):
        self.assertNotIn("connect_timeout", run(SHOW_OPTIONS, "sqlite:///:memory:"))
