"""D-009 option B: the timetable compiled at deploy time is used straight after a wake."""
import io
import os
import tempfile
import time
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase

from myapp import timetable


class BuildTimetableCommandTests(SimpleTestCase):
    def test_a_failed_download_never_fails_the_build(self):
        err = io.StringIO()
        with mock.patch.object(timetable, "download_and_compile", side_effect=RuntimeError("MTA down")):
            call_command("build_timetable", "--out", "/nonexistent/x.json.gz", stdout=io.StringIO(), stderr=err)
        self.assertIn("warning", err.getvalue())

    def test_a_built_table_is_reported(self):
        table = {"patterns": [{"trips": {"WK": [1, 2, 3]}}]}
        out = io.StringIO()
        with mock.patch.object(timetable, "download_and_compile", return_value=table) as build:
            call_command("build_timetable", "--out", "/tmp/t.json.gz", stdout=out)
        build.assert_called_once_with("/tmp/t.json.gz")
        self.assertIn("1 timetable patterns, 3 trips", out.getvalue())


class FreshnessTests(SimpleTestCase):
    def test_recent_file_counts_as_fresh_and_old_or_missing_does_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "timetable.json.gz"
            self.assertFalse(timetable._recent(path))
            path.write_bytes(b"x")
            self.assertTrue(timetable._recent(path))
            old = time.time() - timetable.MAX_AGE_SECONDS - 60
            os.utime(path, (old, old))
            self.assertFalse(timetable._recent(path))

    def test_a_fresh_bundled_file_means_no_download_after_a_wake(self):
        with tempfile.TemporaryDirectory() as tmp:
            bundled, runtime = Path(tmp) / "bundled.json.gz", Path(tmp) / "missing.json.gz"
            timetable.save({"built": "t", "source": "", "services": {}, "patterns": []}, bundled)
            with mock.patch.object(timetable, "BUNDLED_PATH", bundled), mock.patch.object(timetable, "RUNTIME_PATH", runtime), \
                    mock.patch.object(timetable, "downloads_allowed", return_value=True), \
                    mock.patch("threading.Thread") as thread, mock.patch.dict(timetable._state, table=None, loading=False):
                timetable.ensure_loaded()
                thread.assert_not_called()  # no background download: the deploy's copy is fresh


class LoadedPathFreshnessTests(SimpleTestCase):
    """Review of #23 (Codex): freshness comes from the file actually loaded, and a recent decodable file wins."""

    TABLE = {"built": "t", "source": "", "services": {}, "patterns": []}

    def run_ensure(self, runtime, bundled):
        with mock.patch.object(timetable, "BUNDLED_PATH", bundled), mock.patch.object(timetable, "RUNTIME_PATH", runtime), \
                mock.patch.object(timetable, "downloads_allowed", return_value=True), \
                mock.patch("threading.Thread") as thread, \
                mock.patch.dict(timetable._state, table=None, loading=False, loaded_path=None):
            timetable.ensure_loaded()
            return thread, timetable._state["loaded_path"]

    def age(self, path):
        old = time.time() - timetable.MAX_AGE_SECONDS - 60
        os.utime(path, (old, old))

    def test_an_expired_runtime_loses_to_a_recent_bundle_and_nothing_is_downloaded(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime, bundled = Path(tmp) / "runtime.json.gz", Path(tmp) / "bundled.json.gz"
            timetable.save(self.TABLE, runtime)
            timetable.save(self.TABLE, bundled)
            self.age(runtime)
            thread, loaded = self.run_ensure(runtime, bundled)
            self.assertEqual(loaded, bundled)
            thread.assert_not_called()

    def test_a_corrupt_recent_bundle_means_the_old_runtime_is_used_and_refreshed_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            runtime, bundled = Path(tmp) / "runtime.json.gz", Path(tmp) / "bundled.json.gz"
            timetable.save(self.TABLE, runtime)
            bundled.write_bytes(b"not a gzip file")
            self.age(runtime)
            thread, loaded = self.run_ensure(runtime, bundled)
            self.assertEqual(loaded, runtime)
            thread.assert_called_once()  # one background refresh
