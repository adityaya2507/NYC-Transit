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
                    mock.patch("threading.Thread") as thread, mock.patch.dict(timetable._state, table=None, loading=False, loaded_identity=None, fresh_until=None):
                timetable.ensure_loaded()
                thread.assert_not_called()  # no background download: the deploy's copy is fresh


class LoadedPathFreshnessTests(SimpleTestCase):
    """Review of #23 (Codex): freshness comes from the file actually loaded, and a recent decodable file wins."""

    TABLE = {"built": "t", "source": "", "services": {}, "patterns": []}

    def run_ensure(self, runtime, bundled):
        with mock.patch.object(timetable, "BUNDLED_PATH", bundled), mock.patch.object(timetable, "RUNTIME_PATH", runtime), \
                mock.patch.object(timetable, "downloads_allowed", return_value=True), \
                mock.patch("threading.Thread") as thread, \
                mock.patch.dict(timetable._state, table=None, loading=False, loaded_path=None,
                                loaded_identity=None, fresh_until=None):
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


class DecodedRevisionFreshnessTests(SimpleTestCase):
    """Codex's re-review of #23 at d12d1ee: freshness is bound to the revision actually decoded, not to
    whatever file sits at the path later. Synthetic gzip tables only; nothing is downloaded."""

    def table(self, built="t"):
        return {"built": built, "source": "", "services": {}, "patterns": []}

    def age(self, path, seconds=timetable.MAX_AGE_SECONDS + 60):
        old = time.time() - seconds
        os.utime(path, (old, old))

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.runtime = Path(self.tmp.name) / "runtime.json.gz"
        self.bundled = Path(self.tmp.name) / "no-bundle.json.gz"
        self.thread = mock.patch("threading.Thread").start()
        for patcher in (mock.patch.object(timetable, "BUNDLED_PATH", self.bundled),
                        mock.patch.object(timetable, "RUNTIME_PATH", self.runtime),
                        mock.patch.object(timetable, "downloads_allowed", return_value=True),
                        mock.patch.dict(timetable._state, table=None, loading=False, loaded_path=None,
                                        loaded_identity=None, fresh_until=None, unreadable=set())):
            patcher.start()
        self.addCleanup(mock.patch.stopall)

    def replace(self, table):
        """Another writer swaps the file atomically, the way save() does."""
        other = Path(self.tmp.name) / "other.json.gz"
        timetable.save(table, other)
        os.replace(other, self.runtime)

    def test_warm_replacement_with_a_recent_file_is_picked_up_and_nothing_is_downloaded(self):
        timetable.save(self.table("A"), self.runtime)
        timetable.ensure_loaded()
        self.assertEqual(timetable._state["table"].built, "A")
        self.age(self.runtime)  # A is now past MAX_AGE_SECONDS (its file time; the identity changes with it)
        timetable._state["fresh_until"] = time.time() - 1  # ...and so is the revision in memory
        self.replace(self.table("B"))
        timetable.ensure_loaded()
        self.assertEqual(timetable._state["table"].built, "B")
        self.thread.assert_not_called()

    def test_stale_table_does_not_borrow_freshness_from_a_replacement(self):
        """The reproduced gap: A loaded and stale, B dropped in at the same path. A must not count as fresh."""
        timetable.save(self.table("A"), self.runtime)
        self.age(self.runtime)
        timetable.ensure_loaded()
        self.assertEqual(timetable._state["table"].built, "A")
        self.assertEqual(self.thread.call_count, 1)  # A is old: one refresh
        timetable._state["loading"] = False  # that refresh ended without a table
        with mock.patch.object(timetable, "_read_revision", side_effect=RuntimeError("swapped mid-read")):
            self.replace(self.table("B"))
            timetable.ensure_loaded()
        self.assertEqual(timetable._state["table"].built, "A")  # B couldn't be confirmed; A stays usable
        self.assertEqual(self.thread.call_count, 2)  # and A is still stale, so another refresh

    def test_a_corrupt_replacement_keeps_the_fallback_without_calling_it_fresh(self):
        timetable.save(self.table("A"), self.runtime)
        self.age(self.runtime)
        timetable.ensure_loaded()
        timetable._state["loading"] = False
        self.runtime.write_bytes(b"not a gzip file")  # recent but unreadable
        timetable.ensure_loaded()
        self.assertEqual(timetable._state["table"].built, "A")
        self.assertFalse(timetable._loaded_is_fresh())
        self.assertEqual(self.thread.call_count, 2)
        with mock.patch.object(timetable, "_read", wraps=timetable._read) as read:
            timetable._state["loading"] = False
            timetable.ensure_loaded()
            read.assert_not_called()  # the corrupt revision isn't decoded again on every request

    def test_disappearance_keeps_the_table_and_its_own_freshness(self):
        timetable.save(self.table("A"), self.runtime)
        timetable.ensure_loaded()
        self.runtime.unlink()
        timetable.ensure_loaded()
        self.assertEqual(timetable._state["table"].built, "A")
        self.assertTrue(timetable._loaded_is_fresh())  # A was recent when decoded and still is
        self.thread.assert_not_called()

    def test_a_file_replaced_while_it_is_read_counts_as_unreadable(self):
        timetable.save(self.table("A"), self.runtime)
        real = timetable._read

        def read_then_swap(path):
            table = real(path)
            self.replace(self.table("B"))
            return table

        with mock.patch.object(timetable, "_read", side_effect=read_then_swap):
            with self.assertRaises(RuntimeError):
                timetable._read_revision(self.runtime)

    def test_a_built_table_is_fresh_by_its_own_build_time(self):
        """A waiter that read an old file left by a failed builder must not call it fresh."""
        from datetime import datetime, timedelta
        old = (datetime.now(timetable.NEW_YORK) - timedelta(seconds=timetable.MAX_AGE_SECONDS + 60)).isoformat()
        with mock.patch.object(timetable, "_with_file_lock", return_value=self.table(old)):
            timetable.ensure_loaded(background=False)
        self.assertEqual(timetable._state["table"].built, old)
        self.assertFalse(timetable._loaded_is_fresh())
        now = datetime.now(timetable.NEW_YORK).isoformat()
        timetable._state["loading"] = False
        with mock.patch.object(timetable, "_with_file_lock", return_value=self.table(now)):
            timetable.ensure_loaded(background=False)
        self.assertTrue(timetable._loaded_is_fresh())

    def test_cold_start_with_a_malformed_recent_file_falls_back_to_the_older_one(self):
        """Codex at 1638ffa: valid gzip JSON that isn't a usable table (no `services`) must not escape."""
        bundled = Path(self.tmp.name) / "bundled.json.gz"
        timetable.save(self.table("A"), bundled)
        self.age(bundled)
        timetable.save({"built": "B", "patterns": []}, self.runtime)  # recent, decodes, no services
        with mock.patch.object(timetable, "BUNDLED_PATH", bundled):
            timetable.ensure_loaded()
            self.assertEqual(timetable._state["table"].built, "A")
            self.assertFalse(timetable._loaded_is_fresh())
            self.assertEqual(self.thread.call_count, 1)
            timetable._state["loading"] = False
            with mock.patch.object(timetable, "_read", wraps=timetable._read) as read:
                timetable.ensure_loaded()
                read.assert_not_called()  # the rejected revision is skipped on a repeat
            self.assertEqual(timetable._state["table"].built, "A")
            self.assertEqual(self.thread.call_count, 2)

    def test_warm_malformed_replacement_keeps_the_expired_table(self):
        timetable.save(self.table("A"), self.runtime)
        timetable.ensure_loaded()
        timetable._state["fresh_until"] = time.time() - 1  # A expired in memory
        self.replace({"built": "B", "patterns": []})
        timetable.ensure_loaded()
        self.assertEqual(timetable._state["table"].built, "A")
        self.assertFalse(timetable._loaded_is_fresh())
        self.assertEqual(self.thread.call_count, 1)
        timetable._state["loading"] = False
        with mock.patch.object(timetable, "_read", wraps=timetable._read) as read:
            timetable.ensure_loaded()
            read.assert_not_called()
        self.assertEqual(timetable._state["table"].built, "A")
        self.assertEqual(self.thread.call_count, 2)
