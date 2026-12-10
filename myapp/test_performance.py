"""Start-up and performance (F1): the timetable is built in a lower-priority child process."""
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from myapp import timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"


class ChildBuildTests(SimpleTestCase):
    def test_child_build_is_niced_and_its_file_is_read(self):
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "t.json.gz"
            out.write_bytes(FIXTURE.read_bytes())
            done = subprocess.CompletedProcess([], 0, "", "")
            with mock.patch.object(timetable, "RUNTIME_PATH", out), mock.patch("subprocess.run", return_value=done) as run:
                table = timetable.build_lowered()
        command = run.call_args.args[0]
        self.assertEqual(command[0], sys.executable)
        self.assertIn(f"os.nice({timetable.CHILD_NICE})", command[2])
        self.assertIn("download_and_compile()", command[2])
        self.assertGreater(len(table["patterns"]), 1000)

    def test_child_failure_is_an_error_not_a_hang(self):
        done = subprocess.CompletedProcess([], 1, "", "Traceback...\nRuntimeError: No timetable source worked")
        with mock.patch("subprocess.run", return_value=done):
            with self.assertRaisesRegex(RuntimeError, "No timetable source worked"):
                timetable.build_lowered()

    def test_no_child_process_builds_in_process(self):
        with mock.patch("subprocess.run", side_effect=OSError("no fork")), \
                mock.patch.object(timetable, "download_and_compile", return_value={"patterns": []}) as build:
            self.assertEqual(timetable.build_lowered(), {"patterns": []})
        build.assert_called_once()
        with mock.patch.dict("os.environ", {"TIMETABLE_BUILD_PROCESS": "0"}), \
                mock.patch.object(timetable, "download_and_compile", return_value={"patterns": [1]}) as build, \
                mock.patch("subprocess.run") as run:
            self.assertEqual(timetable.build_lowered(), {"patterns": [1]})
        run.assert_not_called()

    def test_the_child_code_starts_django_and_lowers_its_priority(self):
        code = timetable._CHILD_CODE.format(nice=timetable.CHILD_NICE).replace(
            "timetable.download_and_compile()", "print(os.nice(0), timetable.CHILD_NICE)")
        done = subprocess.run([sys.executable, "-c", code], cwd=Path(__file__).resolve().parent.parent,
                              capture_output=True, text=True, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr[-500:])
        niceness, _ = map(int, done.stdout.split())
        self.assertGreaterEqual(niceness, timetable.CHILD_NICE)
