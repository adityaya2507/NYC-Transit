"""BUG-62: an elevator outage blocks the station its equipment number is at, not every station sharing its name.

"Gun Hill Rd" is two stations whose lines overlap: 421 (2/5, White Plains Rd) and 444 (5, Dyre Av). Matching
by name and line blocked both for one broken elevator. Numbers are the MTA's (elevators.json, 24 Dec).
"""
from unittest.mock import patch

from django.test import SimpleTestCase

from . import accessibility
from . import transit as tr

GUN_HILL_WHITE_PLAINS = "421"
GUN_HILL_DYRE = "444"
DYRE_ELEVATOR = "EL198"  # at 444 only


class OutageByEquipmentTests(SimpleTestCase):
    def status(self, **outage):
        base = {"type": "Elevator", "accessible_route": True, "upcoming": False, "since": None, "back": None,
                "station": "Gun Hill Rd", "lines": ["5"]}
        with patch("myapp.elevators.get_outages", return_value=([{**base, **outage}], None)):
            return accessibility.status()

    def test_the_names_really_are_shared(self):
        named = {s["id"] for s in accessibility._name_index()["Gun Hill Rd"]}
        self.assertLessEqual({GUN_HILL_WHITE_PLAINS, GUN_HILL_DYRE}, named)
        self.assertEqual(tr.load_elevators()[DYRE_ELEVATOR]["stations"], [GUN_HILL_DYRE])

    def test_a_listed_elevator_blocks_only_its_own_station(self):
        found = self.status(equipment=DYRE_ELEVATOR)
        self.assertIn(GUN_HILL_DYRE, found.blocked)
        self.assertNotIn(GUN_HILL_WHITE_PLAINS, found.blocked)
        self.assertTrue(found.known)

    def test_an_unlisted_elevator_still_falls_back_to_the_name(self):
        found = self.status(equipment="EL-NOT-IN-THE-LIST")
        self.assertLessEqual({GUN_HILL_WHITE_PLAINS, GUN_HILL_DYRE}, found.blocked)  # errs safe, as before
        self.assertTrue(found.known)

    def test_an_unknown_name_and_number_is_unmatched(self):
        found = self.status(equipment="EL-NOT-IN-THE-LIST", station="Nowhere St")
        self.assertFalse(found.known)
        self.assertEqual(found.unmatched, ["Nowhere St"])
