"""CX-38. Run as a standalone process on Linux, never in a serving worker."""
import gc
import os
import socket
import subprocess
import sys
import weakref
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
TABLE = ROOT / "myapp/testdata/timetable_2017.json.gz"
FIRST_DAY = date(2017, 7, 12)
CYCLES = 50
REPORT_EVERY = 10
BURSTS = 10
TRIPS = 100
FEED = "offline"
TIMEOUT = 5


class Marker:
    """A weakly tracked object owned only by one parsed feed dictionary."""


def check(ok, reason):
    if not ok:
        raise AssertionError(reason)


def rss_kib():
    for line in Path("/proc/self/status").read_text().splitlines():
        if line.startswith("VmRSS:"):
            return int(line.split()[1])
    raise RuntimeError("Linux VmRSS required")


def exercise():
    from myapp import arrivals, timetable
    from myapp.test_transit import fake_feed

    tables = weakref.WeakSet()
    markers = weakref.WeakSet()
    trips = [("A", [("101N", i + 1), ("102N", i + 60)]) for i in range(TRIPS)]
    clock = 1_800_000_000
    stall = False

    def fetch(feed):
        check(feed == FEED, "Unexpected feed")
        if stall:
            raise TimeoutError("synthetic timeout")
        return fake_feed(trips, clock)

    def replace():
        timetable._install(timetable._read(TABLE))
        table = timetable._state["table"]
        tables.add(table)
        for offset in range(7):
            check(any(table.starts_for(FIRST_DAY + timedelta(days=offset))), "Empty day")
        check(len(table._days) <= 5, "Day cache exceeded its bound")

    def refresh():
        data = arrivals.feed_data(FEED, now=clock)
        check(data["timestamp"] == clock and len(data["trips"]) == TRIPS, "Stale or incomplete")
        data["_marker"] = Marker()
        markers.add(data["_marker"])

    with patch.object(arrivals, "fetch_feed", fetch), patch.object(
        arrivals, "time", SimpleNamespace(time=lambda: clock)
    ), ThreadPoolExecutor(max_workers=1) as pool:
        for cycle in range(CYCLES + 1):
            replace()
            for _ in range(BURSTS):
                clock += arrivals.STALE_SERVE_SECONDS + 1
                stall = True
                try:
                    arrivals.feed_data(FEED, now=clock)
                except OSError:
                    pass
                else:
                    raise AssertionError("Expired feed served after timeout")
                check(not arrivals._fetching, "Refresh still in flight")
                stall = False
                refresh()
            # Cancel a queued read while the only worker is occupied. Running
            # calls are never killed. A later submission must still succeed.
            gate = Event()
            occupied = pool.submit(gate.wait, TIMEOUT)
            try:
                queued = pool.submit(arrivals.feed_data, FEED, clock)
                check(queued.cancel(), "Queued request ran unexpectedly")
            finally:
                gate.set()
            check(occupied.result(TIMEOUT), "Worker timed out")
            check(pool.submit(arrivals.feed_age, FEED, clock).result(TIMEOUT) == 0, "Worker unavailable")
            gc.collect()
            check(len(tables) == len(markers) == 1, "Superseded snapshot still referenced")
            check(not arrivals._fetching and len(arrivals._cache) == 1 and len(arrivals._failed) <= 1,
                  "Unexpected feed state")
            if cycle % REPORT_EVERY == 0:
                print(f"cycle={cycle} rss_KiB={rss_kib()} tables={len(tables)} feeds={len(markers)}", flush=True)


def child():
    import django
    with patch.object(socket.socket, "connect", side_effect=AssertionError("Network forbidden")):
        django.setup()
        exercise()


if __name__ == "__main__":
    env = dict(PATH=os.environ["PATH"], PYTHONPATH=str(ROOT),
               DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0")
    subprocess.run([sys.executable, "-c",
                    "import runpy; runpy.run_path('docs/snapshot-drill/replay.py')['child']()"],
                   cwd=ROOT, env=env, timeout=180, check=True)
