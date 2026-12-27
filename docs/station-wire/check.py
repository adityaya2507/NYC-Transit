"""Exercise Django and Gunicorn over a private Unix socket without feed warmups."""
import gzip
import json
import os
from http.client import HTTPConnection
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
URL = "/api/stations/"


def check(condition, reason):
    if not condition:
        raise AssertionError(reason)


class LocalHTTP(HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=10)
        self.path = path

    def connect(self):
        sock = socket.socket(socket.AF_UNIX)
        try:
            sock.settimeout(self.timeout)
            sock.connect(self.path)
        except BaseException:
            sock.close()
            raise
        self.sock = sock


def exercise(client):
    stream = client.sock

    def read(encoding, validator=None):
        headers = {"Accept-Encoding": encoding}
        if validator:
            headers["If-None-Match"] = validator
        client.request("GET", URL, headers=headers)
        response = client.getresponse()
        data = response.read()
        check(client.sock is stream, "connection changed")
        check(response.getheader("Cache-Control") == "no-cache", "revalidation policy")
        check("accept-encoding" in response.getheader("Vary", "").lower(), "missing Vary")
        tag = response.getheader("ETag")
        check(tag and tag.startswith('W/"'), "missing weak tag")
        if validator == tag:
            check(response.status == 304 and data == b"", "expected bodyless 304")
            for name in ("Content-Length", "Transfer-Encoding", "Content-Encoding"):
                check(response.getheader(name) is None, name)
            return tag, data, 0
        check(response.status == 200, "expected full catalog")
        check(response.getheader("Content-Length") == str(len(data)), "wrong body length")
        codec = response.getheader("Content-Encoding", "identity")
        check(codec == encoding, "encoding")
        return tag, gzip.decompress(data) if codec == "gzip" else data, len(data)

    tag, reference, _ = read("identity")
    check(json.loads(reference)["stations"], "empty catalog")
    for encoding in ("gzip", "identity"):
        matched, empty, repeat_size = read(encoding, tag)
        check(matched == tag and not empty, "matching tag produced a body")
        # The next status line also checks that the 304 left no stray bytes.
        current, body, size = read(encoding, '"obsolete"')
        check(current == tag and body == reference, "replacement response")
        print(encoding, "mismatch bytes", size, "match bytes", repeat_size)


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = str(Path(directory) / "http.sock")
        env = dict(PATH=os.environ["PATH"], DJANGO_SETTINGS_MODULE="nyctransit.settings",
                   TIMETABLE_DOWNLOAD="0", PYTHONDONTWRITEBYTECODE="1")
        command = [sys.executable, "-m", "gunicorn", "--no-control-socket", "--bind", "unix:" + path,
                   "--workers", "1", "--threads", "8", "--timeout", "60",
                   "django.core.wsgi:get_wsgi_application()"]
        server = subprocess.Popen(command, env=env, cwd=ROOT)
        client = LocalHTTP(path)
        try:
            deadline = time.monotonic() + 15
            while True:
                check(server.poll() is None, "server exited during startup")
                try:
                    client.connect()
                    break
                except (FileNotFoundError, ConnectionRefusedError):
                    check(time.monotonic() < deadline, "server startup timeout")
                    time.sleep(0.05)
            exercise(client)
        finally:
            client.close()
            if server.poll() is None:
                server.terminate()
            server.wait(timeout=15)


if __name__ == "__main__":
    main()
