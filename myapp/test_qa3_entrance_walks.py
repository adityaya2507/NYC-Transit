"""QA3-11: the walk from a street entrance covers the passage to the platform's own station (batch C item 3).

A joined station's entrances are pooled, and the walk was measured to the nearest of them all. From 8 Av & 44 St the N
at Times Sq counted as 1 minute away, though that entrance belongs to the A/C/E and the MTA's change time from there
to the N is about 6 minutes. Trips then offered trains the rider can't reach."""
from django.test import SimpleTestCase

from myapp import transit as tr

# (street of an entrance, the station it belongs to, the station whose train you want)
CASES = [("8th Ave & 44th St", "163", "11"), ("Church St & Chambers St", "170", "21"),
         ("6th Ave & 16th St", "229", "322"), ("Vanderbilt Ave & 42nd St", "469", "465")]
SLACK_MINUTES = 1  # rounding


class EntranceWalkTests(SimpleTestCase):
    def test_the_walk_includes_the_passage_or_goes_round_by_the_street(self):
        exits, inside = tr.load_exits()["exits"], tr._graph()[2]
        for streets, own, wanted in CASES:
            with self.subTest(f"{streets} -> {tr.station_name(wanted)} [{wanted}]"):
                door = next(e for e in exits[own] if e["streets"] == streets and e.get("entry", True))
                here = (door["lat"], door["lon"])
                passage = next(minutes for other, minutes, joined in inside[own] if other == wanted and joined)
                street = min(tr.walk_minutes(tr.distance_km(here, (e["lat"], e["lon"]))) for e in exits[wanted] if e.get("entry", True))
                used = dict(tr._start_points(None, here))[wanted]
                self.assertGreaterEqual(used, min(passage, street) - SLACK_MINUTES)
