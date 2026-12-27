"""CL-27: an elevator outage doesn't block a station while an identical twin elevator works.

The MTA marks an elevator `redundant` when another one gives the same access (72 St on the Q has five street
elevators with the same description). Wording and numbers below are the MTA's own (equipment list, 24 Dec).
"""
from datetime import datetime, timedelta
from unittest.mock import patch

from django.test import SimpleTestCase

from . import accessibility
from . import elevators
from .management.commands.build_elevators import build

Q_72_ST = "477"
SECOND_AV = "2nd Ave & 72 St (SE corner) to mezzanine for service in both directions"


def row(number, serving=SECOND_AV, redundant="1", mrn="477", lines="Q", **more):
    return {"equipmenttype": "EL", "ADA": "Y", "isactive": "Y", "equipmentno": number, "elevatormrn": mrn,
            "linesservedbyelevator": lines, "serving": serving, "shortdescription": "", "redundant": redundant, **more}


TWINS = {  # what build() makes of 72 St's street elevators and its one platform elevator
    "EL262": {"stations": [Q_72_ST], "lines": ["Q"], "street": "2nd Ave & 72 St (SE corner)", "twins": ["EL264"]},
    "EL264": {"stations": [Q_72_ST], "lines": ["Q"], "street": "2nd Ave & 72 St (SE corner)", "twins": ["EL262"]},
    "EL259": {"stations": [Q_72_ST], "lines": ["Q"]},
}


class BuildTwinTests(SimpleTestCase):
    def test_identical_redundant_elevators_are_twins(self):
        found = build([row("EL262"), row("EL264"), row("EL265", serving=SECOND_AV.upper() + ".  ")])["elevators"]
        self.assertEqual(found["EL262"]["twins"], ["EL264", "EL265"])
        self.assertEqual(found["EL265"]["twins"], ["EL262", "EL264"])

    def test_no_twins_unless_both_are_redundant_and_identical(self):
        for other in (
            row("EL264", redundant="0"),  # the MTA doesn't say it gives the same access
            row("EL264", serving="Mezzanine to downtown A/B/C/D & 1 platforms"),  # Columbus Circle: different places
            row("EL264", mrn="160", lines="B/C"),  # another station
            row("EL264", serving=""),
        ):
            found = build([row("EL262"), other])["elevators"]
            self.assertNotIn("twins", found["EL262"], other)
            self.assertNotIn("twins", found.get("EL264", {}), other)

    def test_a_redundant_elevator_on_its_own_has_no_twin(self):
        self.assertNotIn("twins", build([row("EL262")])["elevators"]["EL262"])

    def test_the_redundant_flag_may_be_a_number(self):
        found = build([row("EL262", redundant=1), row("EL264", redundant=1)])["elevators"]
        self.assertEqual(found["EL262"]["twins"], ["EL264"])

    def test_an_inactive_twin_is_not_a_twin(self):
        found = build([row("EL262"), row("EL264", isactive="N")])["elevators"]
        self.assertNotIn("twins", found["EL262"])


class OutageTwinTests(SimpleTestCase):
    def status(self, *outages, depart=None):
        base = {"type": "Elevator", "accessible_route": True, "upcoming": False, "since": None, "back": None,
                "lines": ["Q"], "station": "72 St"}
        with patch("myapp.transit.load_elevators", return_value=TWINS), \
                patch("myapp.elevators.get_outages", return_value=([{**base, **o} for o in outages], None)):
            return accessibility.status(depart)

    def test_one_twin_out_keeps_the_station_usable(self):
        found = self.status({"equipment": "EL262"})
        self.assertNotIn(Q_72_ST, found.blocked)
        self.assertEqual(found.covered, ["EL262"])
        self.assertTrue(found.known)

    def test_both_twins_out_block_the_station(self):
        found = self.status({"equipment": "EL262"}, {"equipment": "EL264"})
        self.assertIn(Q_72_ST, found.blocked)
        self.assertEqual(found.covered, [])

    def test_an_elevator_without_a_twin_still_blocks_it(self):
        self.assertIn(Q_72_ST, self.status({"equipment": "EL259"}).blocked)
        self.assertIn(Q_72_ST, self.status({"equipment": "EL262"}, {"equipment": "EL259"}).blocked)

    def test_a_twin_scheduled_out_during_the_trip_counts_as_out(self):
        now = datetime.now(elevators.NEW_YORK)
        soon = {"equipment": "EL264", "upcoming": True, "since": now + timedelta(minutes=30), "back": now + timedelta(hours=5)}
        self.assertIn(Q_72_ST, self.status({"equipment": "EL262"}, soon, depart=now).blocked)

    def test_a_twin_scheduled_out_only_after_the_trip_still_works(self):
        now = datetime.now(elevators.NEW_YORK)
        later = {"equipment": "EL264", "upcoming": True, "since": now + timedelta(days=2), "back": now + timedelta(days=3)}
        self.assertNotIn(Q_72_ST, self.status({"equipment": "EL262"}, later, depart=now).blocked)

    def test_an_outage_without_a_number_still_blocks_it(self):
        self.assertIn(Q_72_ST, self.status({"equipment": None}).blocked)


class PlannerTwinTests(SimpleTestCase):
    def test_the_planner_sees_the_station_as_usable(self):
        from . import planner

        outage = {"type": "Elevator", "accessible_route": True, "upcoming": False, "since": None, "back": None,
                  "lines": ["Q"], "station": "72 St", "equipment": "EL262"}
        with patch("myapp.transit.load_elevators", return_value=TWINS), \
                patch("myapp.elevators.get_outages", return_value=([outage], None)):
            blocked, known = planner._blocked_stations(None)
        self.assertNotIn(Q_72_ST, blocked)
        self.assertTrue(known)


class BundledTwinTests(SimpleTestCase):
    def test_twins_point_at_each_other_at_the_same_stations(self):
        from . import transit as tr

        listed = tr.load_elevators()
        for number, entry in listed.items():
            for twin in entry.get("twins", ()):
                self.assertIn(twin, listed, number)
                self.assertIn(number, listed[twin].get("twins", ()), number)
                self.assertEqual(sorted(listed[twin]["stations"]), sorted(entry["stations"]), number)
