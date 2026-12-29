"""Fast checks of sampling and pairing. No Django setup or timetable needed."""
import unittest
from types import SimpleNamespace

from replay import KINDS, select
from report import check


class PairedSampleTests(unittest.TestCase):
    def setUp(self):
        self.pool = [SimpleNamespace(kind=k) for k in KINDS for _ in range(30)]
        self.sample = select(self.pool)
        self.rows = [dict(position=p, index=i, repeat=r, kind=c.kind, errors=[])
                     for r in range(3) for p, (i, c) in enumerate(self.sample)]

    def test_seed_repeats_and_all_strata_are_present(self):
        self.assertEqual(select(self.pool), self.sample)
        check(self.rows)

    def test_incomplete_run(self):
        with self.assertRaises(ValueError):
            check(self.rows[:-1])

    def test_duplicate_row(self):
        self.rows[-1] = self.rows[0]
        with self.assertRaises(ValueError):
            check(self.rows)

    def test_reordered_fixture(self):
        self.rows[300]["index"] += 1
        with self.assertRaises(ValueError):
            check(self.rows)

    def test_failed_oracle(self):
        self.rows[-1]["errors"] = ["arrival mismatch"]
        with self.assertRaises(ValueError):
            check(self.rows)

    def test_missing_kind(self):
        with self.assertRaises(ValueError):
            select(self.pool[10:])


if __name__ == "__main__":
    unittest.main()
