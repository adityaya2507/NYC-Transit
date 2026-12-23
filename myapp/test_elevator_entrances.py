"""CL-16 (BUG-19): the MTA's elevator list says where the street elevators are. Wording below is the MTA's own."""
import json
import tempfile
from pathlib import Path
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase

from . import accessibility
from . import transit as tr
from .management.commands.build_elevators import build, street_place

UNION_SQ_L, UNION_SQ_NQRW, W_181_ST, HOSTOS_4, HOSTOS_25 = "117", "15", "146", "390", "435"


def row(serving, short="", **more):
    return {"equipmenttype": "EL", "ADA": "Y", "isactive": "Y", "equipmentno": "EL1", "elevatormrn": "117",
            "linesservedbyelevator": "L", "serving": serving, "shortdescription": short, **more}


class StreetPlaceTests(SimpleTestCase):
    def test_the_corner_of_an_elevator_from_the_street(self):
        for serving, short, place in (
            ("14 St and 4th Av (NE corner) to mezzanine for L service", "Street to mezzanine", "14 St and 4th Av (NE corner)"),
            ("Street (SW corner of Broadway and W 137 St) to downtown 1 platform.", "", "SW corner of Broadway and W 137 St"),
            ("Dekalb Ave & Flatbush Ave (SW corner) and mezzanine for service", "Street to mezzanine", "Dekalb Ave & Flatbush Ave (SW corner)"),
            ("Amendola Plaza entrance (adjacent to Bruckner Expwy) to mezzanine", "", "Amendola Plaza entrance (adjacent to Bruckner Expwy)"),
            ("149 St & Grand Concourse (SW corner) to mezzanine", "", "149 St & Grand Concourse (SW corner)"),
            ("Street to downtown C/E platform.", "South side of Spring St to downtown platform.", "South side of Spring St"),
            ("Street to platform", "", ""),  # from the street, place not given
        ):
            self.assertEqual(street_place(row(serving, short)), place, serving)

    def test_an_elevator_that_starts_inside_the_station_never_counts(self):
        for serving, short in (
            ("mezzanine to L platform for service in both directions", "Mezzanine to L platform"),
            ("Upper mezzanine (184 St & Ft Washington Av) to lower mezzanine", "Upper to lower mezzanine"),
            ("Transit Center concourse to downtown 4/5 platform", "Mezzanine to downtown 4/5"),
            ("Oculus main level to Fulton Center level", "Downtown R/W to Fulton Center & Oculus"),
            ("Uptown 6 platform to underpass downtown 6", "Mezzanine to underpass"),
            ("footbridge to Manhattan-bound C platform", "Footbridge to Manhattan-bound C"),
            ("Passageway to Manhattan-bound platform", ""),
            ("Fulton St", ""),  # doesn't say it goes anywhere
            ("", ""), (None, None),
        ):
            self.assertIsNone(street_place(row(serving, short)), serving)


class BuildTests(SimpleTestCase):
    def test_only_accessible_working_elevators_at_our_stations(self):
        text = "14 St to mezzanine"
        self.assertEqual(len(build([row(text)])["elevators"]), 1)
        for change in ({"ADA": "N"}, {"isactive": "N"}, {"equipmenttype": "ES"}, {"elevatormrn": "99999"}, {"equipmentno": ""}):
            self.assertEqual(build([row(text, **change)])["elevators"], {}, change)

    def test_stations_come_from_both_id_columns(self):
        found = build([row("149 St to mezzanine", elevatormrn="0390", elevatorsgtfsstopid="222/415", linesservedbyelevator="2/4/5")])
        self.assertEqual(found["elevators"]["EL1"]["stations"], [HOSTOS_4, HOSTOS_25])

    def test_a_broken_download_never_replaces_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            source, out = Path(folder) / "in.json", Path(folder) / "out.json"
            for content in ("[]", json.dumps([row("14 St to mezzanine")]), "not json", '{"error": "x"}'):
                source.write_text(content)
                with self.assertRaises(CommandError):
                    call_command("build_elevators", equipments=str(source), out=str(out))
                self.assertFalse(out.exists())


class BundledDataTests(SimpleTestCase):
    def test_most_accessible_stations_now_have_a_known_step_free_entrance(self):
        unknown = [s["name"] for s in tr.catalog()["stations"]
                   if s["accessibility"] != "Not ADA accessible" and not accessibility.entrance_known(s["id"])]
        self.assertLessEqual(len(unknown), 10, unknown)  # 65 before

    def test_known_stations(self):
        self.assertEqual(tr.street_elevators(UNION_SQ_L), ["14 St and 4th Av (NE corner)"])
        self.assertEqual(tr.street_elevators(UNION_SQ_NQRW), ["14 St and 4th Av (NE corner)"])
        self.assertTrue(accessibility.entrance_known(UNION_SQ_L))

    def test_181_st_stays_unverified_because_its_elevators_start_inside(self):
        self.assertEqual(tr.street_elevators(W_181_ST), [])
        self.assertFalse(accessibility.entrance_known(W_181_ST))

    def test_an_elevator_must_serve_the_stations_own_lines(self):
        other_line = {"EL1": {"stations": [UNION_SQ_L], "lines": ["4", "5", "6"], "street": "Somewhere"}}
        with patch.object(tr, "load_elevators", return_value=other_line):
            self.assertEqual(tr.street_elevators(UNION_SQ_L), [])

    def test_without_the_file_nothing_becomes_verified(self):
        with patch.object(tr, "load_elevators", return_value={}):
            self.assertFalse(accessibility.entrance_known(UNION_SQ_L))


class TripTests(SimpleTestCase):
    def option(self, start, end):
        place = lambda sid: {"id": sid, "name": tr.station_name(sid)}
        return {"legs": [{"kind": "ride", "from": place(start), "to": place(end)}], "labels": []}

    def test_a_trip_says_where_the_elevator_is(self):
        option = self.option(UNION_SQ_L, "119")
        accessibility.grade_options([option], set(), True)
        self.assertEqual(option["accessibility"]["status"], "verified")
        self.assertIn({"station": "14 St-Union Sq", "at": ["14 St and 4th Av (NE corner)"]}, option["accessibility"]["elevators"])

    def test_a_broken_elevator_still_wins(self):
        option = self.option(UNION_SQ_L, "119")
        accessibility.grade_options([option], {UNION_SQ_L}, True)
        self.assertEqual(option["accessibility"]["status"], "not_step_free")

    def test_a_broken_elevator_is_never_recommended(self):
        # Union Sq's only street elevator is out: the trip must not send the rider to it.
        option = self.option(UNION_SQ_L, "119")
        accessibility.grade_options([option], {UNION_SQ_L}, True)
        self.assertEqual([e["station"] for e in option["accessibility"]["elevators"]
                          if e["station"] == "14 St-Union Sq"], [])

    def test_a_station_that_is_not_accessible_gets_no_elevator(self):
        option = self.option(UNION_SQ_L, "119")
        with patch.object(tr, "is_step_free", side_effect=lambda sid: sid != UNION_SQ_L):
            accessibility.grade_options([option], set(), True)
        self.assertNotIn("14 St-Union Sq", [e["station"] for e in option["accessibility"]["elevators"]])

    def test_unchecked_outages_flag_the_elevator(self):
        option = self.option(UNION_SQ_L, "119")
        accessibility.grade_options([option], set(), False)
        self.assertEqual(option["accessibility"]["status"], "unverified")
        self.assertIn({"station": "14 St-Union Sq", "at": ["14 St and 4th Av (NE corner)"], "outages_unknown": True},
                      option["accessibility"]["elevators"])

    def test_checked_outages_do_not_flag_the_elevator(self):
        option = self.option(UNION_SQ_L, "119")
        accessibility.grade_options([option], set(), True)
        self.assertTrue(all("outages_unknown" not in e for e in option["accessibility"]["elevators"]))


class OutageByNumberTests(SimpleTestCase):
    def status(self, **outage):
        base = {"type": "Elevator", "accessible_route": True, "upcoming": False, "since": None, "back": None,
                "lines": ["L"], "station": "A name we don't know", "equipment": "EL217"}
        with patch("myapp.elevators.get_outages", return_value=([{**base, **outage}], None)):
            return accessibility.status()

    def test_an_outage_with_an_unknown_station_name_is_placed_by_its_number(self):
        found = self.status()
        self.assertTrue(found.known)
        self.assertLessEqual({UNION_SQ_L, UNION_SQ_NQRW}, found.blocked)

    def test_an_outage_we_cannot_place_at_all_still_makes_the_check_unknown(self):
        self.assertFalse(self.status(equipment="EL99999").known)
