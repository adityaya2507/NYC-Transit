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


class UpdateKindsTests(SimpleTestCase):
    """--kinds-only: the committed file keeps its corners and street names; only kinds change."""

    def run_update(self, rows, current):
        import json
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "entrances.json"
            path.write_text(json.dumps(rows))
            return build_exits.update_kinds(path, current)

    def row(self, sid, lat, lon, kind, exit_allowed="YES"):
        return {"station_id": sid, "entrance_latitude": str(lat), "entrance_longitude": str(lon),
                "entrance_type": kind, "exit_allowed": exit_allowed}

    def current(self):
        return {"note": "n", "sources": ["s"], "complexes": {"1": "9"}, "exits": {"1": [
            {"kind": "stairs", "corner": "NE", "streets": "A St & 1 Av", "lat": 40.1, "lon": -73.9, "entry": True},
            {"kind": "stairs", "corner": "SW", "streets": "A St & 2 Av", "lat": 40.2, "lon": -73.8, "entry": False},
        ]}}

    def test_only_the_combined_entrance_changes_and_keeps_its_corner(self):
        data, changes = self.run_update([self.row("1", 40.1, -73.9, "Stair/Ramp"), self.row("1", 40.2, -73.8, "Stair")], self.current())
        self.assertEqual(changes, [("1", 40.1, -73.9, "stairs", "ramp")])
        ramp = next(e for e in data["exits"]["1"] if e["kind"] == "ramp")
        self.assertEqual((ramp["corner"], ramp["streets"], ramp["entry"]), ("NE", "A St & 1 Av", True))
        self.assertEqual((data["note"], data["sources"], data["complexes"]), ("n", ["s"], {"1": "9"}))

    def test_exits_without_a_row_at_the_same_point_or_station_are_untouched(self):
        rows = [self.row("2", 40.1, -73.9, "Elevator"), self.row("1", 40.1001, -73.9, "Elevator"),
                self.row("1", 40.2, -73.8, "Elevator", exit_allowed="NO")]
        data, changes = self.run_update(rows, self.current())
        self.assertEqual(changes, [])
        self.assertEqual(data["exits"], self.current()["exits"])

    def test_the_workflow_never_rebuilds_without_the_street_corners(self):
        from pathlib import Path

        flow = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "exits-data.yml").read_text()
        self.assertIn("--kinds-only", flow)
        self.assertEqual(flow.count("python manage.py build_exits --entrances /tmp/entrances.json\n"), 0)


class ShippedExitsTests(SimpleTestCase):
    def test_great_kills_and_arthur_kill_have_their_ramp_entrances(self):
        # Both are listed by the MTA as "Stair/Ramp" (exits-out-3, 23 Dec 2026); Great Kills was in BUG-19.
        from myapp import accessibility, transit

        for sid in ("513", "523"):
            self.assertTrue(transit.exits_for(sid, step_free=True), sid)
            self.assertTrue(accessibility.entrance_known(sid), sid)
