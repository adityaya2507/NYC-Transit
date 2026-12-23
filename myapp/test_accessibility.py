"""Step-free trips (X1): elevator outages are used when known, and the answer says when they weren't."""
from datetime import datetime
from pathlib import Path
from unittest import mock

from django.test import TestCase

from myapp import planner, timetable

FIXTURE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"


class StepFreeHonestyTests(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.table = timetable.Timetable(timetable._read(FIXTURE))

    def trip(self, **extra):
        with mock.patch("myapp.timetable.current", return_value=self.table), \
                mock.patch("myapp.mta.route_statuses", return_value={}):
            return self.client.get("/api/trip/", {"from": "40", "to": "447", "step_free": "1",
                                                  "depart": int(datetime(2017, 7, 12, 12, tzinfo=timetable.NEW_YORK).timestamp()), **extra}).json()

    def test_outages_checked(self):
        with mock.patch("myapp.elevators.get_outages", return_value=([], None)):
            data = self.trip()
        self.assertEqual(data["basis"], "timetable")
        self.assertIs(data["elevator_outages_considered"], True)

    def test_outage_feed_down_is_said(self):
        with mock.patch("myapp.elevators.get_outages", side_effect=OSError("feed down")):
            data = self.trip()
        self.assertTrue(data["options"])
        self.assertIs(data["elevator_outages_considered"], False)

    def test_an_elevator_out_keeps_the_trip_off_that_station(self):
        first = None
        with mock.patch("myapp.elevators.get_outages", return_value=([], None)):
            first = self.trip()
        used = {leg[end]["id"] for o in first["options"] for leg in o["legs"] if leg["kind"] == "ride" for end in ("from", "to")}
        from myapp import transit as tr
        middle = sorted(used - set(tr._siblings("40")) - set(tr._siblings("447")))  # your own ends are always allowed
        self.assertTrue(middle, "expected a change of trains on a step-free Atlantic Av -> Flushing trip")
        st = tr.station(middle[0])
        outage = {"station": st["name"], "lines": [], "type": "Elevator", "upcoming": False, "accessible_route": True}
        with mock.patch("myapp.elevators.get_outages", return_value=([outage], None)):
            second = self.trip()
        for o in second["options"]:
            for leg in o["legs"]:
                if leg["kind"] == "ride":
                    self.assertNotIn(middle[0], (leg["from"]["id"], leg["to"]["id"]))

    def test_typical_times_fallback_says_outages_were_not_checked(self):
        # The typical-times planner uses outages too since CL-12; here the feed is down (no data yet).
        feed_down = mock.patch.multiple("myapp.elevators", get_outages=mock.Mock(return_value=([], "feed down")),
                                        data_age_seconds=mock.Mock(return_value=None))
        with mock.patch("myapp.planner.plan_timed", return_value=None), mock.patch("myapp.mta.route_statuses", return_value={}), feed_down:
            data = self.client.get("/api/trip/", {"from": "11", "to": "40", "step_free": "1"}).json()
        self.assertEqual(data["basis"], "typical")
        self.assertIs(data["elevator_outages_considered"], False)
        plain = None
        with mock.patch("myapp.planner.plan_timed", return_value=None), mock.patch("myapp.mta.route_statuses", return_value={}):
            plain = self.client.get("/api/trip/", {"from": "11", "to": "40"}).json()
        self.assertNotIn("elevator_outages_considered", plain)
