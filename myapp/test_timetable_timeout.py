"""CL-24: a child timetable build that runs past its time limit never restarts the build in the web process.

In production (23 Dec, d575a29) the niced child wrote the timetable after about 15 minutes, but hadn't exited when
the 15-minute limit hit. `TimeoutExpired` is a `SubprocessError`, so the build started again in-process, on a tenth
of a CPU next to the web requests. Health then said `ready: true` (a request had read the child's file) but
`loading: true` for over an hour.
"""
import os
import subprocess
import tempfile
import time
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from myapp import timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"


def timeout(*args, **kwargs):
    raise subprocess.TimeoutExpired(cmd="child", timeout=timetable.CHILD_TIMEOUT_SECONDS)


class ChildTimeoutTests(SimpleTestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.out = Path(self.dir.name) / "timetable.json.gz"

    def build(self, run):
        with mock.patch.object(timetable, "RUNTIME_PATH", self.out), \
                mock.patch("subprocess.run", side_effect=run), \
                mock.patch.object(timetable, "download_and_compile") as in_process:
            try:
                return timetable.build_lowered(), in_process
            except RuntimeError as error:
                return error, in_process

    def test_timeout_after_the_child_saved_the_table_uses_that_table(self):
        def saves_then_times_out(*args, **kwargs):
            self.out.write_bytes(FIXTURE.read_bytes())
            timeout()
        table, in_process = self.build(saves_then_times_out)
        in_process.assert_not_called()
        self.assertIsInstance(table, dict)
        self.assertGreater(len(table["patterns"]), 1000)

    def test_a_file_saved_during_the_build_counts_even_if_its_time_trails_the_clock(self):
        # Seen in CI: the kernel stamped the file a few ms before time.time() said the build started.
        def saves_with_a_coarse_time_then_times_out(*args, **kwargs):
            timetable.save(timetable._read(FIXTURE), self.out)
            behind = time.time() - 30
            os.utime(self.out, (behind, behind))
            timeout()
        table, in_process = self.build(saves_with_a_coarse_time_then_times_out)
        in_process.assert_not_called()
        self.assertIsInstance(table, dict)

    def test_a_table_saved_just_before_the_build_doesnt_count(self):
        # CL-24b: a file from an earlier build is rejected however close its time is to the start of this one.
        self.out.write_bytes(FIXTURE.read_bytes())
        result, in_process = self.build(timeout)
        in_process.assert_not_called()
        self.assertIsInstance(result, RuntimeError)

    def test_a_child_that_replaces_an_older_table_counts(self):
        self.out.write_bytes(b"older table")

        def replaces_then_times_out(*args, **kwargs):
            timetable.save(timetable._read(FIXTURE), self.out)
            timeout()
        table, in_process = self.build(replaces_then_times_out)
        in_process.assert_not_called()
        self.assertIsInstance(table, dict)

    def test_timeout_without_a_table_is_an_error_not_an_in_process_rebuild(self):
        result, in_process = self.build(timeout)
        in_process.assert_not_called()
        self.assertIsInstance(result, RuntimeError)
        self.assertIn("timed out", str(result))

    def test_an_older_file_from_before_the_build_doesnt_count(self):
        self.out.write_bytes(FIXTURE.read_bytes())
        old = time.time() - 3600
        os.utime(self.out, (old, old))
        result, in_process = self.build(timeout)
        in_process.assert_not_called()
        self.assertIsInstance(result, RuntimeError)

    def test_loading_ends_after_a_timeout(self):
        with mock.patch.object(timetable, "RUNTIME_PATH", self.out), \
                mock.patch.object(timetable, "BUNDLED_PATH", Path(self.dir.name) / "none.json.gz"), \
                mock.patch.object(timetable, "downloads_allowed", return_value=True), \
                mock.patch("subprocess.run", side_effect=timeout), \
                mock.patch.object(timetable, "download_and_compile") as in_process, \
                mock.patch.dict(timetable._state, {"table": None, "loading": False, "error": None}):
            timetable.ensure_loaded(background=False)
            self.assertFalse(timetable._state["loading"])
            self.assertIn("timed out", timetable._state["error"])
        in_process.assert_not_called()

    def test_a_child_that_cannot_start_still_builds_in_process(self):
        with mock.patch("subprocess.run", side_effect=OSError("no fork")), \
                mock.patch.object(timetable, "download_and_compile", return_value={"patterns": []}) as build:
            self.assertEqual(timetable.build_lowered(), {"patterns": []})
        build.assert_called_once()


class BuildPhaseTests(SimpleTestCase):
    """CL-24 diagnostics: health says where a background build is, so a stuck `loading: true` explains itself."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.out = Path(self.dir.name) / "timetable.json.gz"
        patcher = mock.patch.dict(timetable._state, {"table": None, "loading": False, "error": None,
                                                     "loading_since": None, "phase": None, "phase_since": None})
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_health_shows_the_child_phase_while_the_child_runs(self):
        seen = {}

        def child(*args, **kwargs):
            seen.update(timetable.status())
            self.out.write_bytes(FIXTURE.read_bytes())
            return subprocess.CompletedProcess(args, 0, "", "")

        with mock.patch.object(timetable, "RUNTIME_PATH", self.out), \
                mock.patch.object(timetable, "BUNDLED_PATH", Path(self.dir.name) / "none.json.gz"), \
                mock.patch.object(timetable, "downloads_allowed", return_value=True), \
                mock.patch("subprocess.run", side_effect=child):
            timetable.ensure_loaded(background=False)
        self.assertTrue(seen["loading"])
        self.assertEqual(seen["phase"], timetable.PHASE_CHILD)
        self.assertRegex(seen["loading_since"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00$")
        self.assertIsNotNone(seen["phase_since"])
        done = timetable.status()
        self.assertTrue(done["ready"])
        self.assertFalse(done["loading"])
        self.assertIsNone(done["phase"])
        self.assertIsNone(done["loading_since"])

    def test_an_in_process_build_reports_each_step(self):
        phases = []
        real = timetable._set_phase

        def record(phase):
            phases.append(phase)
            real(phase)

        class Response:
            def __init__(self, data):
                self.data = data

            def read(self, *args):
                return self.data

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        with mock.patch.object(timetable, "_set_phase", side_effect=record), \
                mock.patch.object(timetable, "SOURCES", ["https://example.invalid/gtfs.zip"]), \
                mock.patch("urllib.request.urlopen", return_value=Response(b"zip")), \
                mock.patch("zipfile.ZipFile"), \
                mock.patch.object(timetable, "compile_gtfs", return_value={"patterns": {"p": 1}}), \
                mock.patch.object(timetable, "save"):
            timetable.download_and_compile(self.out)
        self.assertEqual(phases, [timetable.PHASE_DOWNLOADING, timetable.PHASE_COMPILING, timetable.PHASE_SAVING])

    def test_idle_health_has_no_phase(self):
        status = timetable.status()
        self.assertFalse(status["loading"])
        self.assertIsNone(status["phase"])
        self.assertIsNone(status["loading_since"])


class OrphanedTimetableLoadTests(SimpleTestCase):
    """BUG-53 / production 9bc05aa: a load begun in gunicorn's parent left `loading: true` in the worker for good."""

    def test_a_load_with_no_thread_in_this_process_is_cleared(self):
        import os
        import threading
        from unittest import mock
        saved = dict(timetable._state)
        dead = threading.Thread(target=lambda: None)
        dead.start()
        dead.join()
        try:
            for loader, pid in ((dead, os.getpid()), (threading.current_thread(), os.getpid() + 1)):
                timetable._state.update(loading=True, loading_since=1.0, loader=loader, pid=pid)
                with mock.patch.object(timetable, "downloads_allowed", return_value=False), \
                        self.assertLogs("myapp.timetable", level="WARNING"):
                    timetable.ensure_loaded()
                self.assertFalse(timetable._state["loading"])
                self.assertIsNone(timetable._state["loading_since"])
        finally:
            timetable._state.clear()
            timetable._state.update(saved)
