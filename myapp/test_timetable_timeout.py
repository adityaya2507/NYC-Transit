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
