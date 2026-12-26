import unittest

from compare import PAIRS, compare, export, p95


def rows(**changes):
    sample = dict(digest="same", p50_us=1000, p95_us=2000, peak_kib=65536, queries=0)
    return [dict(sample, **changes) for _ in range(PAIRS)]


class TriageTests(unittest.TestCase):
    def test_p95_tracks_sample_count(self):
        for size, expected in ((1, 1), (20, 19), (21, 20), (100, 95), (101, 96)):
            with self.subTest(size=size):
                self.assertEqual(p95(range(1, size + 1)), expected)

    def test_material_disjoint_regression(self):
        result = compare(rows(), rows(p50_us=1300, p95_us=2900, peak_kib=86016, queries=1))
        self.assertEqual(result["flags"], ["p50_us", "p95_us", "peak_kib", "queries"])
        self.assertEqual(result["status"], "review")

    def test_no_flags_for_improvements_small_changes_or_overlapping_ranges(self):
        self.assertEqual(compare(rows(), rows(p50_us=1050, queries=0.01))["status"], "no flag")
        self.assertEqual(compare(rows(p50_us=5), rows(p50_us=50))["flags"], [])
        self.assertEqual(compare(rows(), rows(p95_us=200))["flags"], [])
        noisy = rows(p95_us=6000)
        noisy[0]["p95_us"] = 1900
        self.assertEqual(compare(rows(), noisy)["flags"], [])

    def test_output_changes_preclude_speed_claim(self):
        changed = rows(p50_us=5000)
        changed[-1]["digest"] = "different"
        self.assertEqual(compare(rows(), changed), {"status": "changed response", "flags": []})

    def test_no_partial_pairs_or_revision_expressions(self):
        with self.assertRaises(ValueError):
            compare(rows()[:-1], rows())
        with self.assertRaises(ValueError):
            export("HEAD~1", None)
