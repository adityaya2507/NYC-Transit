"""CL-21: MTA entrance types the exits builder reads (build_exits.entrance_kind).

The MTA lists some entrances with two types at once ("Stair/Ramp"). Read as plain stairs, a step-free trip
could never use them. An entrance with a ramp or an elevator in it is that, and an unknown word is stairs
(the safe guess for step-free trips) and is reported.
"""
from django.test import SimpleTestCase

from myapp.management.commands import build_exits


class EntranceKindTests(SimpleTestCase):
    def test_known_single_types_are_unchanged(self):
        for raw, kind in build_exits.KINDS.items():
            self.assertEqual(build_exits.entrance_kind(raw), kind, raw)

    def test_a_stair_and_ramp_entrance_is_a_ramp(self):
        self.assertEqual(build_exits.entrance_kind("Stair/Ramp"), "ramp")
        self.assertEqual(build_exits.entrance_kind("Ramp/Stair"), "ramp")

    def test_an_elevator_in_a_combined_type_wins(self):
        self.assertEqual(build_exits.entrance_kind("Stair/Elevator"), "elevator")
        self.assertEqual(build_exits.entrance_kind("Ramp / Elevator"), "elevator")

    def test_spacing_and_case_do_not_matter(self):
        self.assertEqual(build_exits.entrance_kind("  stair / ramp "), "ramp")
        self.assertEqual(build_exits.entrance_kind("ELEVATOR"), "elevator")

    def test_unknown_or_missing_types_are_stairs_and_are_reported(self):
        unknown = set()
        self.assertEqual(build_exits.entrance_kind("Tunnel", unknown), "stairs")
        self.assertEqual(build_exits.entrance_kind("", unknown), "stairs")
        self.assertEqual(build_exits.entrance_kind(None, unknown), "stairs")
        self.assertEqual(unknown, {"Tunnel"})

    def test_a_combined_type_with_an_unknown_part_keeps_the_known_part(self):
        unknown = set()
        self.assertEqual(build_exits.entrance_kind("Stair/Tunnel", unknown), "stairs")
        self.assertEqual(build_exits.entrance_kind("Tunnel/Ramp", unknown), "ramp")
        self.assertEqual(unknown, {"Tunnel"})


class BuildTests(SimpleTestCase):
    def test_a_stair_and_ramp_entrance_is_offered_to_step_free_trips(self):
        import json
        import tempfile
        from pathlib import Path

        from myapp.stations import catalog

        station = next(s for s in catalog()["stations"] if "lat" in s)
        row = {"station_id": station["id"], "exit_allowed": "YES", "entry_allowed": "YES", "complex_id": "1",
               "entrance_latitude": str(station["lat"] + 0.0005), "entrance_longitude": str(station["lon"]),
               "entrance_type": "Stair/Ramp"}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "entrances.json"
            path.write_text(json.dumps([row]))
            unknown = set()
            data = build_exits.build(path, None, unknown)
        self.assertEqual([e["kind"] for e in data["exits"][station["id"]]], ["ramp"])
        self.assertEqual(unknown, set())
