"""Batch C, Claude 2 item 1 (#3, 8125779964): a timetable write interrupted half way keeps the last usable file."""
import tempfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from . import timetable


class InterruptedWriteTests(SimpleTestCase):
    def test_an_interrupted_write_keeps_the_previous_file_and_leaves_no_temporary_one(self):
        folder = Path(tempfile.mkdtemp())
        path = folder / "timetable.json.gz"
        timetable.save({"built": "old", "patterns": []}, path)
        good = path.read_bytes()

        def dump_half(table, f, **kw):
            f.write('{"built": "new", "patt')  # part of the new file is on disk when the process is stopped
            raise KeyboardInterrupt
        with mock.patch.object(timetable.json, "dump", dump_half), self.assertRaises(KeyboardInterrupt):
            timetable.save({"built": "new", "patterns": []}, path)
        self.assertEqual(path.read_bytes(), good)
        self.assertEqual(timetable._read(path)["built"], "old")
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ["timetable.json.gz"])

    def test_two_writers_at_once_never_corrupt_the_file(self):
        # the shared-.tmp race Codex found in buses.save on #224 applies here too (Muse on #236)
        import threading
        path = Path(tempfile.mkdtemp()) / "timetable.json.gz"
        a_table, b_table = {"built": "a", "patterns": []}, {"built": "b", "patterns": []}
        real_dump, in_dump, release, errors = timetable.json.dump, threading.Event(), threading.Event(), []

        def dump(table, f, **kw):
            if table is a_table:
                in_dump.set()
                release.wait(10)
            return real_dump(table, f, **kw)

        def write_a():
            try:
                timetable.save(a_table, path)
            except Exception as error:  # noqa: BLE001
                errors.append(error)
        with mock.patch.object(timetable.json, "dump", dump):
            a = threading.Thread(target=write_a)
            a.start()
            self.assertTrue(in_dump.wait(10))
            timetable.save(b_table, path)
            self.assertEqual(timetable._read(path)["built"], "b")
            release.set()
            a.join(10)
        self.assertEqual(errors, [])
        self.assertEqual(timetable._read(path)["built"], "a")  # whole and readable; A replaced last
        self.assertEqual([p.name for p in path.parent.iterdir()], ["timetable.json.gz"])

    def test_a_complete_write_replaces_it(self):
        path = Path(tempfile.mkdtemp()) / "timetable.json.gz"
        timetable.save({"built": "old", "patterns": []}, path)
        timetable.save({"built": "new", "patterns": []}, path)
        self.assertEqual(timetable._read(path)["built"], "new")
