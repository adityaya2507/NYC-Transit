"""IN-17: the bus schedule starts loading at start-up, not on the first trip that needs a bus."""
import runpy
import sys
import threading
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses, timetable

ROOT = Path(buses.__file__).resolve().parent.parent


class WarmStartTests(SimpleTestCase):
    def setUp(self):
        self.saved = dict(buses._state)
        buses._state.update({"buses": None, "loading": False, "error": None})

    def tearDown(self):
        buses._state.clear()
        buses._state.update(self.saved)

    def test_it_loads_in_the_background_once_the_timetable_is_done(self):
        busy = iter([True, True, False])
        with patch.object(buses, "load", return_value="schedule") as load, \
                patch.object(buses, "WARM_START_POLL_SECONDS", 0.01):
            buses.warm_start(busy=lambda: next(busy)).join(timeout=5)
            buses.current(wait_seconds=5)
        load.assert_called_once()
        self.assertEqual(buses._state["buses"], "schedule")

    def test_a_broken_busy_check_still_loads(self):
        def broken():
            raise RuntimeError("no timetable")
        with patch.object(buses, "load", return_value="schedule"):
            buses.warm_start(busy=broken).join(timeout=5)
            buses.current(wait_seconds=5)
        self.assertEqual(buses._state["buses"], "schedule")

    def test_it_gives_up_waiting_and_loads_anyway(self):
        with patch.object(buses, "load", return_value="schedule"), \
                patch.object(buses, "WARM_START_MAX_WAIT_SECONDS", 0.05), \
                patch.object(buses, "WARM_START_POLL_SECONDS", 0.01):
            buses.warm_start(busy=lambda: True).join(timeout=5)
            buses.current(wait_seconds=5)
        self.assertEqual(buses._state["buses"], "schedule")



class WorkerStartTests(SimpleTestCase):
    """BUG-91: with gunicorn's preload, a load started in the parent process never reached the workers."""

    def setUp(self):
        self.conf = runpy.run_path(str(ROOT / "gunicorn.conf.py"))
        saved, lock = dict(timetable._state), timetable._lock

        def restore():
            timetable._state.clear()
            timetable._state.update(saved)
            timetable._lock = lock
        self.addCleanup(restore)

    def test_each_worker_starts_the_bus_schedule(self):
        with patch.object(timetable, "ensure_loaded") as loaded, patch.object(buses, "warm_start") as warm:
            self.conf["post_worker_init"](None)
        loaded.assert_called_once_with()
        warm.assert_called_once()
        timetable._state["loading"] = True
        self.assertTrue(warm.call_args.kwargs["busy"]())  # it waits for the timetable's own load

    def test_wsgi_does_not_start_it_in_the_parent_process(self):
        self.assertNotIn("warm_start(", (ROOT / "nyctransit" / "wsgi.py").read_text())

    def test_a_forked_worker_forgets_the_parents_unfinished_load(self):
        timetable._state.update({"loading": True, "loading_since": 1.0, "phase": "download", "phase_since": 1.0, "table": "kept"})
        timetable._lock = threading.Lock()
        timetable._lock.acquire()
        self.conf["post_fork"](None, None)
        self.assertFalse(timetable._state["loading"])
        self.assertIsNone(timetable._state["phase"])
        self.assertEqual(timetable._state["table"], "kept")  # a table the parent already loaded is shared
        self.assertTrue(timetable._lock.acquire(blocking=False))

    def test_without_preload_there_is_nothing_to_forget(self):
        timetable._state["loading"] = True
        with patch.dict("sys.modules"):
            del sys.modules["myapp.timetable"]
            self.conf["post_fork"](None, None)
        self.assertTrue(timetable._state["loading"])
