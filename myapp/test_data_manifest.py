"""A2-09: every bundled dataset is in the provenance manifest, unchanged since it was recorded."""
import copy
import json

from django.test import SimpleTestCase

from . import data_manifest


class ManifestTests(SimpleTestCase):
    def test_the_manifest_matches_the_bundled_data(self):
        self.assertEqual(data_manifest.problems(), [],
                         "a bundled data file changed: run `python manage.py data_manifest --write` and say why in the PR")

    def test_every_file_has_a_licence_row_and_a_rebuild_note(self):
        files = json.loads(data_manifest.MANIFEST.read_text())["files"]
        self.assertTrue(files)
        for name, entry in files.items():
            self.assertTrue(entry["licence"] and entry["rebuild"], name)
            self.assertEqual(len(entry["sha256"]), 64, name)

    def test_drift_is_reported(self):
        recorded = json.loads(data_manifest.MANIFEST.read_text())
        changed = copy.deepcopy(recorded)
        name = next(iter(changed["files"]))
        changed["files"][name]["sha256"] = "0" * 64
        changed["files"]["gone.json"] = changed["files"][name]
        del changed["files"][next(n for n in changed["files"] if n not in (name, "gone.json"))]
        found = data_manifest.problems(changed)
        self.assertTrue(any(p.startswith(f"{name}: changed") for p in found))
        self.assertTrue(any(p.startswith("gone.json: in MANIFEST.json but no longer bundled") for p in found))
        self.assertTrue(any("bundled but not in MANIFEST.json" in p for p in found))

    def test_bus_coverage_is_recorded(self):
        files = json.loads(data_manifest.MANIFEST.read_text())["files"]
        first, last = files["bus.json.gz"]["covers"]
        self.assertTrue(len(first) == len(last) == 8 and first <= last)

    def test_a_changed_licence_or_rebuild_note_is_drift_too(self):
        recorded = json.loads(data_manifest.MANIFEST.read_text())
        name = next(iter(recorded["files"]))
        for field in ("licence", "rebuild", "covers"):
            changed = copy.deepcopy(recorded)
            changed["files"][name][field] = "something else"
            found = data_manifest.problems(changed)
            self.assertEqual(len(found), 1, (field, found))
            self.assertTrue(found[0].startswith(f"{name}: {field} differs from MANIFEST.json"), found)
