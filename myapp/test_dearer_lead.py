"""CL-82 / BUG-105: a trip that pays twice by its transfers (not only along the street) is shown first only when it
saves SECOND_FARE_MIN_SAVING_SECONDS over the best cheaper trip on OMNY alone."""
from datetime import datetime
from unittest.mock import patch

from django.test import SimpleTestCase

from . import buses, journey_checks, planner, timetable
from . import transit as tr

NY = timetable.NEW_YORK
FOURTH_AV = "212"  # 4 Av-9 St
BELLEROSE_EDGE = (40.7223, -73.7785)
MINUTE = 60


def option(fare, arrive, transfers=1, name="", reentry=False, omny=True):
    return {"fare": {"total": fare}, "arrive_at": arrive, "leave_at": 0, "transfers": transfers, "name": name,
            "reentry": reentry, "omny": omny}


def lead_of(options, lead=None, arrive_by=False):
    when = (lambda o: -o["leave_at"]) if arrive_by else (lambda o: o["arrive_at"])
    lead = lead or min(options, key=when)
    return planner._cheaper_lead(lead, options, when, lambda o: o["reentry"], lambda o: o["omny"])["name"]


class CheaperLeadTests(SimpleTestCase):
    def test_a_second_fare_by_transfers_must_save_five_minutes(self):
        dear, cheap = option(6.0, 3600, 3, "dear"), option(3.0, 3600 + 150, 2, "cheap")  # BUG-105: 2.5 min
        self.assertEqual(lead_of([dear, cheap]), "cheap")
        cheap["arrive_at"] = 3600 + 5 * MINUTE  # saves exactly 5 minutes: worth it
        self.assertEqual(lead_of([dear, cheap]), "dear")

    def test_the_street_reentry_rule_is_unchanged(self):
        walk_out, inside = option(6.0, 3600, name="walk_out", reentry=True), option(3.0, 3600 + 240, name="inside")
        self.assertEqual(lead_of([walk_out, inside]), "inside")
        inside["fare"]["total"] = 6.0  # one fare along the street is still the thing to avoid, whatever the total
        self.assertEqual(lead_of([walk_out, inside]), "inside")

    def test_a_street_reentry_never_gives_way_to_a_dearer_trip(self):
        """Codex on #296: $6 along the street must not give way to $9 inside the gates, either way round."""
        walk_out, dearer = option(6.0, 3600, name="walk_out", reentry=True), option(9.0, 3750, name="dearer")
        walk_out["leave_at"], dearer["leave_at"] = 1000, 850
        self.assertEqual(lead_of([walk_out, dearer]), "walk_out")
        self.assertEqual(lead_of([walk_out, dearer], arrive_by=True), "walk_out")
        same = option(6.0, 3750, name="same")  # the same $6 inside the gates still goes first
        same["leave_at"] = 850
        self.assertEqual(lead_of([walk_out, dearer, same]), "same")
        self.assertEqual(lead_of([walk_out, dearer, same], arrive_by=True), "same")

    def test_each_extra_fare_must_earn_its_five_minutes(self):
        nine, six, three = option(9.0, 0, name="nine"), option(6.0, 4 * MINUTE, name="six"), option(3.0, 8 * MINUTE, name="three")
        self.assertEqual(lead_of([nine, six, three]), "three")
        three["arrive_at"] = 9 * MINUTE + 1  # the $6 one saves over 5 min on the $3 one, the $9 one only 4 on the $6
        self.assertEqual(lead_of([nine, six, three]), "six")

    def test_the_same_fare_or_dearer_never_takes_the_lead(self):
        fast, same, dearer = option(3.0, 0, name="fast"), option(3.0, 60, name="same"), option(6.0, 30, name="dearer")
        self.assertEqual(lead_of([fast, same, dearer]), "fast")

    def test_railroad_ferry_express_or_unpriced_trips_are_not_compared(self):
        lirr, subway = option(None, 0, name="lirr", omny=False), option(3.0, 60, name="subway")
        self.assertEqual(lead_of([lirr, subway]), "lirr")
        express, local = option(7.25, 0, name="express", omny=False), option(3.0, 60, name="local")
        self.assertEqual(lead_of([express, local]), "express")  # the express-bus rule has already judged it
        dear, ferry = option(6.0, 0, name="dear"), option(3.0, 60, name="ferry", omny=False)
        self.assertEqual(lead_of([dear, ferry]), "dear")  # a trip needing another ticket isn't the cheaper one
        dear, unpriced = option(6.0, 0, name="dear"), option(None, 60, name="unpriced")
        self.assertEqual(lead_of([dear, unpriced]), "dear")

    def test_arrive_by_compares_departures(self):
        dear, cheap = option(6.0, 0, name="dear"), option(3.0, 0, name="cheap")
        dear["leave_at"], cheap["leave_at"] = 1000, 1000 - 3 * MINUTE  # the cheap one sets off 3 min earlier
        self.assertEqual(lead_of([dear, cheap], arrive_by=True), "cheap")
        cheap["leave_at"] = 1000 - 6 * MINUTE
        self.assertEqual(lead_of([dear, cheap], arrive_by=True), "dear")

    def test_quickest_cheaper_one_wins_then_fewer_changes(self):
        dear = option(6.0, 0, 3, "dear")
        a, b = option(3.0, 120, 2, "a"), option(3.0, 120, 1, "b")
        self.assertEqual(lead_of([dear, a, b]), "b")


class MatrixLeadTests(SimpleTestCase):
    """BUG-105's examples, offline on the 2017 test timetable with CL-73's bus stops."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = journey_checks.load_timetable()
        buses.current(wait_seconds=60)

    def plan(self, **ask):
        with patch("myapp.timetable.current", return_value=self.table), \
                patch.object(timetable, "downloads_allowed", return_value=False):
            return planner.plan_timed(live=False, **ask)["options"]

    def test_fourth_av_to_bellerose_leads_with_one_fare(self):
        options = self.plan(start=FOURTH_AV, start_name=tr.station_name(FOURTH_AV), goal_point=BELLEROSE_EDGE,
                            depart=datetime(2017, 7, 12, 21, 0, tzinfo=NY))
        self.assertEqual(options[0]["fare"]["total"], 3.0)
        dear = [o for o in options if o["fare"]["total"] == 6.0]
        self.assertTrue(dear, "the $6 trip that walks less is still offered")
        self.assertLess(options[0]["arrive_at"] - dear[0]["arrive_at"], planner.SECOND_FARE_MIN_SAVING_SECONDS)
        self.assertIn("fastest", dear[0]["labels"])

    def test_canarsie_to_190_st(self):
        options = self.plan(location=(40.6328, -73.8992), goal="145", goal_name=tr.station_name("145"),
                            depart=datetime(2017, 7, 12, 8, 0, tzinfo=NY))
        self.assertEqual(options[0]["fare"]["total"], 3.0)
        self.assertIn(6.0, [o["fare"]["total"] for o in options])
