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

    def test_a_complete_write_replaces_it(self):
        path = Path(tempfile.mkdtemp()) / "timetable.json.gz"
        timetable.save({"built": "old", "patterns": []}, path)
        timetable.save({"built": "new", "patterns": []}, path)
        self.assertEqual(timetable._read(path)["built"], "new")
