"""CL-31 (BUG-59): exits listed under the wrong station.

Both MTA entrance files put a few exits on the wrong station: Herald Sq had four of Union Sq's stairs
(Broadway & 14th St, 1.6 km away), Union St (R) a Greenpoint Av elevator (6.4 km), 86 St (R) the 77 St
stairs and Prince's Bay one 2.5 km off. A trip ending at Herald Sq listed "Broadway & 14th St" among its
exits, and a walk to Herald Sq from Union Sq was sent to the Union Sq stairs. Any exit more than
MISPLACED_EXIT_KM from its own station is dropped, when exits.json is read and when it is built.
"""
import json
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.management import call_command
from django.test import SimpleTestCase

from myapp import transit
from myapp.management.commands import build_exits
from myapp.map_data import distance_km
from myapp.stations import catalog

HERALD_SQ = "12"
UNION_ST = "28"
BAY_RIDGE_86 = "38"
UNION_SQ_POINT = (40.7355, -73.9906)  # 4th Ave & 15th St, beside Union Sq's stairs
GREENPOINT_AV_POINT = (40.7306, -73.9542)


def _stations():
    return {s["id"]: s for s in catalog()["stations"]}


class ShippedExitsTests(SimpleTestCase):
    def test_no_exit_is_far_from_its_own_station(self):
        stations = _stations()
        far = [(sid, e.get("streets"), round(distance_km((stations[sid]["lat"], stations[sid]["lon"]), (e["lat"], e["lon"])), 2))
               for sid, listed in transit.load_exits()["exits"].items() for e in listed
               if sid in stations and distance_km((stations[sid]["lat"], stations[sid]["lon"]), (e["lat"], e["lon"])) > transit.MISPLACED_EXIT_KM]
        self.assertEqual(far, [])

    def test_herald_sq_lists_only_its_own_exits(self):
        streets = {e["streets"] for e in transit.exits_for(HERALD_SQ)}
        self.assertTrue(streets)
        self.assertFalse({"Broadway & 14th St", "Broadway & 16th St", "4th Ave & 15th St"} & streets, streets)

    def test_a_walk_to_herald_sq_from_union_sq_heads_for_herald_sq(self):
        entrance, km = transit.nearest_entrance(HERALD_SQ, UNION_SQ_POINT)
        self.assertIsNotNone(entrance)
        self.assertGreater(km, 1.3)  # Herald Sq is 1.5 km up Broadway, not across the street

    def test_union_st_has_no_step_free_entrance_in_greenpoint(self):
        self.assertEqual(transit.exits_for(UNION_ST, step_free=True), [])
        entrance, _ = transit.nearest_entrance(UNION_ST, GREENPOINT_AV_POINT, step_free=True)
        self.assertIsNone(entrance)

    def test_86_st_keeps_its_own_stairs_but_not_77_sts(self):
        streets = {e["streets"] for e in transit.exits_for(BAY_RIDGE_86)}
        self.assertNotIn("4th Ave & 76th St", streets)
        self.assertTrue(streets)

    def test_only_the_misplaced_exits_go(self):
        raw = json.loads(transit.EXITS_PATH.read_text())["exits"]
        kept = transit.load_exits()["exits"]
        dropped = sum(len(v) for v in raw.values()) - sum(len(v) for v in kept.values())
        self.assertEqual(dropped, len(transit.misplaced_exits(raw, _stations())))
        self.assertLessEqual(dropped, 10)  # a handful of data errors, not a station's whole list
        self.assertEqual(set(kept), set(raw))


class MisplacedExitsTests(SimpleTestCase):
    stations = {"1": {"id": "1", "lat": 40.75, "lon": -73.99}, "2": {"id": "2"}}

    def exit_(self, lat, lon, kind="stairs"):
        return {"kind": kind, "corner": "N", "streets": "", "lat": lat, "lon": lon, "entry": True}

    def test_far_exits_are_found_and_dropped_near_ones_kept(self):
        near, far = self.exit_(40.752, -73.99), self.exit_(40.76, -73.99)  # 0.22 km, 1.1 km
        exits = {"1": [near, far]}
        found = transit.misplaced_exits(exits, self.stations)
        self.assertEqual([(sid, e) for sid, e, _ in found], [("1", far)])
        self.assertEqual(transit.without_misplaced(exits, self.stations), {"1": [near]})

    def test_a_station_without_coordinates_or_unknown_keeps_its_exits(self):
        exits = {"2": [self.exit_(41.0, -74.0)], "9": [self.exit_(41.0, -74.0)]}
        self.assertEqual(transit.without_misplaced(exits, self.stations), exits)

    def test_two_identical_exits_are_judged_one_by_one(self):
        far = self.exit_(40.76, -73.99)
        exits = {"1": [dict(far), dict(far), self.exit_(40.7501, -73.99)]}
        self.assertEqual(len(transit.without_misplaced(exits, self.stations)["1"]), 1)


class BuilderTests(SimpleTestCase):
    def test_the_builder_drops_an_exit_far_from_its_station_and_says_so(self):
        import tempfile

        station = next(s for s in catalog()["stations"] if "lat" in s)
        row = lambda dlat, kind: {"station_id": station["id"], "exit_allowed": "YES", "entry_allowed": "YES",
                                  "complex_id": "1", "entrance_latitude": str(station["lat"] + dlat),
                                  "entrance_longitude": str(station["lon"]), "entrance_type": kind}
        with tempfile.TemporaryDirectory() as folder:
            entrances = Path(folder) / "entrances.json"
            entrances.write_text(json.dumps([row(0.0005, "Stair"), row(0.03, "Elevator")]))  # 55 m and 3.3 km
            out = Path(folder) / "exits.json"
            stdout = StringIO()
            with mock.patch.object(build_exits, "EXITS_PATH", out):
                call_command("build_exits", entrances=str(entrances), stdout=stdout)
            written = json.loads(out.read_text())["exits"][station["id"]]
        self.assertEqual([e["kind"] for e in written], ["stairs"])
        self.assertIn("Dropped: station %s" % station["id"], stdout.getvalue())
