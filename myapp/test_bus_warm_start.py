"""IN-17: the bus schedule starts loading at start-up, not on the first trip that needs a bus."""
from unittest.mock import patch

from django.test import SimpleTestCase

from myapp import buses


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

    def test_wsgi_starts_it(self):
        from pathlib import Path
        text = (Path(buses.__file__).parent.parent / "nyctransit" / "wsgi.py").read_text()
        self.assertIn("buses.warm_start(", text)


class OrphanedLoadTests(SimpleTestCase):
    """Production 9bc05aa: buses said `loading: true` for good. Under gunicorn --preload the load began in the
    parent; the forked worker kept the flag but not the thread. A load with no live thread here starts again."""

    def setUp(self):
        self.saved = dict(buses._state)

    def tearDown(self):
        buses._state.clear()
        buses._state.update(self.saved)

    def stuck(self, **kw):
        buses._state.update({"buses": None, "loading": True, "error": None, "loader": None, "pid": None, **kw})

    def test_a_flag_left_by_another_process_is_cleared_and_the_load_runs(self):
        import os
        import threading
        alive = threading.Thread(target=lambda: None)
        alive.is_alive = lambda: True  # a thread "alive" in the parent, but this is another process
        self.stuck(loader=alive, pid=os.getpid() + 1)
        with self.assertLogs("myapp.buses", level="WARNING"):
            self.assertIsNotNone(buses.current(wait_seconds=60))
        self.assertFalse(buses._state["loading"])

    def test_a_flag_whose_thread_died_is_cleared(self):
        import os
        import threading
        dead = threading.Thread(target=lambda: None)
        dead.start()
        dead.join()
        self.stuck(loader=dead, pid=os.getpid())
        with self.assertLogs("myapp.buses", level="WARNING"):
            self.assertIsNotNone(buses.current(wait_seconds=60))

    def test_health_restarts_a_stuck_load(self):
        self.stuck()
        with self.assertLogs("myapp.buses", level="WARNING"):
            buses.status()
        self.assertTrue(buses._state["loading"] or buses._state["buses"] is not None)
        buses.current(wait_seconds=60)
        self.assertTrue(buses.status()["ready"])

    def test_a_load_really_under_way_is_left_alone(self):
        import os
        import threading
        gate = threading.Event()
        worker = threading.Thread(target=gate.wait, daemon=True)
        worker.start()
        self.stuck(loader=worker, pid=os.getpid())
        try:
            self.assertFalse(buses._orphaned(buses._state))
            self.assertIsNone(buses.current())  # still loading: no second load started
            self.assertIs(buses._state["loader"], worker)
        finally:
            gate.set()


class PostForkTests(SimpleTestCase):
    def test_gunicorn_restarts_the_loads_in_a_preloaded_worker(self):
        import importlib.util
        from pathlib import Path
        from unittest import mock
        spec = importlib.util.spec_from_file_location("gconf", Path(__file__).resolve().parent.parent / "gunicorn.conf.py")
        conf = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(conf)
        with mock.patch("myapp.timetable.ensure_loaded") as ensure, mock.patch("myapp.buses.warm_start") as warm:
            conf.post_fork(None, None)
        ensure.assert_called_once()
        warm.assert_called_once()


class FailedLoadRetryTests(SimpleTestCase):
    """Codex on #235: a load that failed once (a passing read error) set `error` and was never tried again."""

    def setUp(self):
        self.saved = dict(buses._state)
        buses._state.update({"buses": None, "loading": False, "error": None, "loader": None, "pid": None, "failed_at": None})

    def tearDown(self):
        buses._state.clear()
        buses._state.update(self.saved)

    def flaky(self):
        from unittest import mock
        real, calls = buses.load, []

        def load():
            calls.append(1)
            if len(calls) == 1:
                raise OSError("boom")
            return real()
        return mock.patch.object(buses, "load", load), calls

    def test_a_failed_load_is_tried_again_after_a_while(self):
        patcher, calls = self.flaky()
        with patcher, self.assertLogs("myapp.buses", level="WARNING"):
            self.assertIsNone(buses.current(wait_seconds=5))
            self.assertEqual(buses.status()["error"], "boom")
            self.assertIsNone(buses.current(wait_seconds=5))  # too soon: no new read on every request
            self.assertEqual(len(calls), 1)
            buses._state["failed_at"] -= buses.LOAD_RETRY_SECONDS + 1
            self.assertIsNotNone(buses.current(wait_seconds=60))
        self.assertEqual(len(calls), 2)
        self.assertTrue(buses.status()["ready"])
        self.assertIsNone(buses.status()["error"])

    def test_health_alone_retries_a_failed_load(self):
        patcher, calls = self.flaky()
        with patcher, self.assertLogs("myapp.buses", level="WARNING"):
            buses.current(wait_seconds=5)
            buses._state["failed_at"] -= buses.LOAD_RETRY_SECONDS + 1
            buses.status()  # no trip needed
            buses.current(wait_seconds=60)
        self.assertEqual(len(calls), 2)
        self.assertTrue(buses.status()["ready"])


class StuckLoadTests(SimpleTestCase):
    """#235: production sat at `loading: true` for 38 min without --preload, its loader thread apparently alive.
    Health now says for how long and whether the thread lives; past LOAD_STUCK_SECONDS the stack is logged and
    a fresh load starts."""

    def setUp(self):
        self.saved = dict(buses._state)

    def tearDown(self):
        buses._state.clear()
        buses._state.update(self.saved)

    def test_a_load_running_too_long_is_logged_and_started_again(self):
        import os
        import threading
        import time
        gate = threading.Event()
        hung = threading.Thread(target=gate.wait, daemon=True, name="buses")
        hung.start()
        buses._state.update({"buses": None, "loading": True, "error": None, "loader": hung, "pid": os.getpid(),
                             "failed_at": None, "loading_since": time.time() - buses.LOAD_STUCK_SECONDS - 5})
        try:
            self.assertTrue(buses._stuck(buses._state))
            with self.assertLogs("myapp.buses", level="ERROR") as logs:
                schedule = buses.current(wait_seconds=60)
            self.assertIsNotNone(schedule)
            self.assertIn("in wait", "\n".join(logs.output))  # the hung thread's stack (threading.Event.wait)
            self.assertIsNot(buses._state["loader"], hung)
            self.assertTrue(buses.status()["ready"])
        finally:
            gate.set()

    def test_a_load_given_up_on_never_overwrites_its_replacement(self):
        """Copilot G2: the stuck load finishes after the fresh one succeeded; the fresh schedule stays."""
        import os
        import threading
        import time
        from unittest import mock
        release_old = threading.Event()
        calls = []

        def fake_load(path=buses.BUNDLED_PATH):
            calls.append(threading.current_thread())
            if len(calls) == 1:
                release_old.wait(10)
                return "stale-worker"
            return "replacement-worker"

        buses._state.update({"buses": None, "loading": False, "error": None, "loader": None, "pid": None,
                             "failed_at": None, "loading_since": None, "stuck_restarts": 0})
        with mock.patch.object(buses, "load", fake_load):
            buses.current()
            old = buses._state["loader"]
            buses._state["loading_since"] = time.time() - buses.LOAD_STUCK_SECONDS - 5
            with self.assertLogs("myapp.buses", level="ERROR"):
                self.assertEqual(buses.current(wait_seconds=10), "replacement-worker")
            release_old.set()
            old.join(10)
        self.assertFalse(old.is_alive())
        self.assertEqual(buses._state["buses"], "replacement-worker")
        self.assertFalse(buses._state["loading"])
        self.assertIsNone(buses._state["error"])
        self.assertEqual(os.getpid(), buses._state["pid"])

    def test_stuck_restarts_are_capped_then_reported(self):
        """Account 3 on #235: a stuck thread can't be stopped, so only STUCK_RESTART_LIMIT fresh loads start."""
        import os
        import threading
        import time
        from unittest import mock
        gate = threading.Event()
        loads = []

        def hang(path=buses.BUNDLED_PATH):
            loads.append(1)
            gate.wait(10)
            return "late"

        buses._state.update({"buses": None, "loading": False, "error": None, "loader": None, "pid": None,
                             "failed_at": None, "loading_since": None, "stuck_restarts": 0})
        try:
            with mock.patch.object(buses, "load", hang), self.assertLogs("myapp.buses", level="ERROR"):
                buses.current()
                for _ in range(buses.STUCK_RESTART_LIMIT + 2):
                    if buses._state["loading"]:
                        buses._state["loading_since"] = time.time() - buses.LOAD_STUCK_SECONDS - 5
                    buses.current()
                    time.sleep(0.05)
                health = buses.status()
            self.assertEqual(len(loads), buses.STUCK_RESTART_LIMIT + 1)
            self.assertFalse(health["ready"])
            self.assertFalse(health["loading"])
            self.assertIn("not retrying", health["error"])
            self.assertFalse(buses._retry_due(buses._state, now=time.time() + 10 * buses.LOAD_RETRY_SECONDS))
        finally:
            gate.set()
        self.assertEqual(os.getpid(), buses._state["pid"])

    def test_health_says_how_long_and_whether_the_thread_lives(self):
        import os
        import threading
        import time
        gate = threading.Event()
        worker = threading.Thread(target=gate.wait, daemon=True)
        worker.start()
        buses._state.update({"buses": None, "loading": True, "error": None, "loader": worker, "pid": os.getpid(),
                             "failed_at": None, "loading_since": time.time() - 42})
        try:
            health = buses.status()
            self.assertTrue(health["loading"])
            self.assertTrue(health["loader_alive"])
            self.assertGreaterEqual(health["loading_for_s"], 42)
        finally:
            gate.set()


class ThreadStartFailsTests(SimpleTestCase):
    """#235 lead: on main, `loading` was set before the loader thread started; if start() raised (can't start new
    thread), the flag stayed on with no thread, no error and 0 patterns, production's exact state."""

    def setUp(self):
        self.saved = dict(buses._state)
        buses._state.update({"buses": None, "loading": False, "error": None, "loader": None, "pid": None,
                             "failed_at": None, "loading_since": None})

    def tearDown(self):
        buses._state.clear()
        buses._state.update(self.saved)

    def test_a_thread_that_cannot_start_is_recorded_then_retried_after_the_cooldown(self):
        """Codex on #242: a start failure is recorded (safe error, failed_at), never raised, and retried only after
        LOAD_RETRY_SECONDS, so health stays responsive and there's no tight retry loop."""
        import threading
        import time
        from unittest import mock
        real_start, calls = threading.Thread.start, []

        def start(thread):
            calls.append(thread.name)
            if len(calls) == 1:
                raise RuntimeError("can't start new thread")
            return real_start(thread)
        with mock.patch.object(threading.Thread, "start", start):
            with self.assertLogs("myapp.buses", level="ERROR") as logs:
                self.assertIsNone(buses.current())
            self.assertIn("can't start new thread", "\n".join(logs.output))  # the detail goes to the log
            health = buses.status()
            self.assertEqual(health["error"], buses.START_FAILED_ERROR)  # and not to the public answer
            self.assertFalse(health["loading"])
            buses.status()
            buses.current()
            self.assertEqual(len(calls), 1)  # inside the cooldown: no new attempt
            buses._state["failed_at"] = time.time() - buses.LOAD_RETRY_SECONDS - 1
            buses.status()  # health alone retries after the cooldown
            self.assertIsNotNone(buses.current(wait_seconds=60))
        self.assertEqual(len(calls), 2)
        self.assertTrue(buses.status()["ready"])

    def test_health_survives_a_start_failure_on_an_idle_state(self):
        """Codex's repro: idle past the warm-start window, Thread.start raises inside health itself."""
        import threading
        import time
        from unittest import mock

        def start(thread):
            raise RuntimeError("can't start new thread")
        buses._state.update(warm_start_at=time.time() - buses.WARM_START_MAX_WAIT_SECONDS - 5, stuck_restarts=0)
        with mock.patch.object(threading.Thread, "start", start), self.assertLogs("myapp.buses", level="ERROR"):
            first, second = buses.status(), buses.status()
        for health in (first, second):
            self.assertFalse(health["ready"])
            self.assertFalse(health["loading"])
            self.assertEqual(health["error"], buses.START_FAILED_ERROR)
        self.assertIsNone(buses._state["loader"])


class NeverStartedTests(SimpleTestCase):
    """Account 3 on #3 (8128885085): production showed buses `ready: false, loading: false`, no error, 298 s after a
    boot. Health alone now starts the load once the warm start's window is over."""

    def setUp(self):
        self.saved = dict(buses._state)

    def tearDown(self):
        buses._state.clear()
        buses._state.update(self.saved)

    def _idle(self, warm_start_at):
        buses._state.update({"buses": None, "loading": False, "error": None, "loader": None, "pid": None,
                             "failed_at": None, "loading_since": None, "stuck_restarts": 0,
                             "warm_start_at": warm_start_at})

    def test_health_starts_a_load_that_never_began(self):
        import time
        from unittest import mock
        self._idle(time.time() - buses.WARM_START_MAX_WAIT_SECONDS - 5)
        with mock.patch.object(buses, "load", return_value="loaded") as load:
            buses.status()
            buses._state["loader"].join(5)
        self.assertEqual(load.call_count, 1)
        self.assertEqual(buses._state["buses"], "loaded")

    def test_health_waits_during_the_warm_start_window(self):
        import time
        from unittest import mock
        self._idle(time.time())
        with mock.patch.object(buses, "load", return_value="loaded") as load:
            health = buses.status()
        self.assertEqual(load.call_count, 0)
        self.assertFalse(health["loading"])

    def test_a_missing_schedule_is_logged_once(self):
        import time
        from unittest import mock
        self._idle(time.time() - buses.WARM_START_MAX_WAIT_SECONDS - 5)
        buses._state["missing_logged"] = False
        with mock.patch.object(buses, "BUNDLED_PATH", buses.BUNDLED_PATH.with_name("nope.json.gz")), \
                self.assertLogs("myapp.buses", level="ERROR") as logs:
            buses.status()
            buses.status()
        self.assertEqual(len([line for line in logs.output if "no bus schedule" in line]), 1)
        self.assertFalse(buses._state["loading"])
