"""BUG-92: "Same platform" at W 4 St and 145 St only between lines on the same level."""
from django.test import SimpleTestCase

from . import transit as tr

W4 = "167"  # A32 (A C E, upper) + D20 (B D F M, lower)
ST145 = "151"  # A12 (A C, upper) + D13 (B D, lower)
SPRING_ST = "168"  # C E
TWENTY_THIRD_F = "228"  # F M
ST116_C = "154"
ST155_BD = "220"


def changes_at(station, trip):
    legs = trip["legs"]
    return [(legs[i - 1].get("route"), legs[i + 1].get("route"), leg["how"])
            for i, leg in enumerate(legs) if leg["kind"] == "transfer" and leg["at"].get("id") == station]


class SameLevelTests(SimpleTestCase):
    def test_lines_on_one_level_share_platforms(self):
        for station, pairs in ((W4, [("A", "C"), ("C", "E"), ("A", "E"), ("B", "D"), ("D", "F"), ("F", "M"), ("B", "M")]),
                               (ST145, [("A", "C"), ("B", "D")])):
            for a, b in pairs:
                self.assertTrue(tr.same_level(station, a, b), (station, a, b))
                self.assertTrue(tr.same_level(station, b, a), (station, b, a))

    def test_lines_on_different_levels_do_not(self):
        for station, pairs in ((W4, [("A", "D"), ("E", "F"), ("C", "M"), ("A", "B")]),
                               (ST145, [("A", "D"), ("C", "B"), ("A", "B"), ("C", "D")])):
            for a, b in pairs:
                self.assertFalse(tr.same_level(station, a, b), (station, a, b))
                self.assertFalse(tr.same_level(station, b, a), (station, b, a))

    def test_express_variants_and_other_stations(self):
        self.assertTrue(tr.same_level(W4, "FX", "M"))
        self.assertFalse(tr.same_level(W4, "FX", "E"))
        self.assertFalse(tr.same_level(W4, "Q", "A"))  # a line the table doesn't place: never promise across
        self.assertTrue(tr.same_level("461", "7", "N"))  # Queensboro Plaza is unchanged
        self.assertTrue(tr.same_level("120", "1", "2"))  # stations with one level are unchanged


class TripWordingTests(SimpleTestCase):
    def test_f_to_e_at_w4_is_another_platform(self):
        for start, end in ((TWENTY_THIRD_F, SPRING_ST), (SPRING_ST, TWENTY_THIRD_F)):
            seen = [c for o in tr.plan_trip(end, start=start)["options"] for c in changes_at(W4, o)]
            self.assertTrue(seen)
            for before, after, how in seen:
                self.assertEqual(how, tr.OTHER_PLATFORM, (before, after))

    def test_c_to_d_at_145_is_another_platform(self):
        seen = [c for o in tr.plan_trip(ST155_BD, start=ST116_C)["options"] for c in changes_at(ST145, o)]
        self.assertTrue(seen)
        for before, after, how in seen:
            if not tr.same_level(ST145, before, after):
                self.assertEqual(how, tr.OTHER_PLATFORM, (before, after))
