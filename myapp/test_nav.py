"""Door-to-door navigation: entrance/exit data covers every MTA entrance and picks the near one."""
import json

from django.test import SimpleTestCase

from . import transit
from .map_data import distance_km

BARCLAYS_CENTER = {"lat": 40.6826, "lon": -73.9754, "name": "Barclays Center"}


class EntranceDataTests(SimpleTestCase):
    def test_every_mta_entrance_row_was_used(self):
        # data.ny.gov returns 1,000 rows unless asked for more; the MTA lists ~2,100 entrances.
        data = json.loads(transit.EXITS_PATH.read_text())
        self.assertGreater(sum(len(v) for v in data["exits"].values()), 1900)
        self.assertGreater(len(data["complexes"]), 450)

    def test_exit_for_barclays_center_is_the_plaza_not_4th_avenue(self):
        door = transit.door("338", BARCLAYS_CENTER, entering=False)
        self.assertLess(distance_km((door["lat"], door["lon"]), (BARCLAYS_CENTER["lat"], BARCLAYS_CENTER["lon"])), 0.2)

    def test_step_free_still_uses_an_elevator(self):
        door = transit.door("338", BARCLAYS_CENTER, entering=False, step_free=True)
        self.assertEqual(door["kind"], "elevator")
