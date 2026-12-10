"""Alerts and the journey (L1): kinds of change, and whether an alert touches the stops you ride."""
from datetime import timedelta

from django.test import SimpleTestCase, TestCase
from django.utils import timezone

from myapp import planned
from myapp.test_lines import make_alert, ts


class KindTests(SimpleTestCase):
    def test_kinds(self):
        cases = {
            "Planned - Part Suspended": "suspended", "Suspended": "suspended", "Planned - Stops Skipped": "stops_skipped",
            "Reroute": "reroute", "Planned - Express to Local": "reroute", "Reduced Service": "reduced",
            "Planned - Trains Less Frequent": "reduced", "Delays": "delays", "Slow Speeds": "delays",
            "Station Notice": "station", "Boarding Change": "other", "": "other",
        }
        for alert_type, kind in cases.items():
            self.assertEqual(planned.kind_of(alert_type), kind, alert_type)


def ride(route, ids):
    return {"kind": "ride", "route": route, "from": {"id": ids[0]}, "to": {"id": ids[-1]}, "stops": [{"id": i} for i in ids]}


class ImpactTests(SimpleTestCase):
    def test_your_stops_line_elsewhere(self):
        rides = [ride("A", ["a1", "a2", "a3"]), ride("2", ["b1", "b2"])]
        self.assertEqual(planned.journey_impact({"routes": ["A"], "stations": ["a2"]}, rides), "your_stops")
        self.assertEqual(planned.journey_impact({"routes": ["A"], "stations": ["z9"]}, rides), "elsewhere")
        self.assertEqual(planned.journey_impact({"routes": ["A"], "stations": []}, rides), "line")
        # a station you pass on the 2 doesn't count for an alert about the A
        self.assertEqual(planned.journey_impact({"routes": ["A"], "stations": ["b1"]}, rides), "elsewhere")


class AnnotateTripTests(TestCase):
    def test_trip_marks_alerts_at_its_stops_first(self):
        index = planned._stop_index()
        here = index["A27"][0]  # a station on the A in Manhattan
        far = index["H04"][0]  # one in the Rockaways
        now = timezone.now()
        window = [(ts(now - timedelta(hours=1)), ts(now + timedelta(hours=3)))]
        make_alert("far", "Planned - Part Suspended", "No [A] trains in the Rockaways", ["A"], window, stops=["H04"])
        make_alert("here", "Planned - Stops Skipped", "[A] trains skip a station", ["A"], window, stops=["A27"])
        make_alert("line", "Planned - Reroute", "Some [A] trains run via the F", ["A"], window)
        leg = ride("A", ["x0", here, "x2"])
        leg["depart"] = ts(now + timedelta(minutes=5))
        leg["arrive"] = ts(now + timedelta(minutes=25))
        result = planned.annotate_trip({"options": [{"legs": [leg], "minutes": 20}]})
        option = result["options"][0]
        self.assertEqual([w["affects"] for w in option["planned_work"]], ["your_stops", "line", "elsewhere"])
        self.assertEqual(option["planned_work"][0]["id"], "here")
        self.assertTrue(option["disrupted_stops"])
        self.assertNotEqual(here, far)

    def test_nothing_at_your_stops_is_not_flagged(self):
        now = timezone.now()
        make_alert("far", "Planned - Part Suspended", "No [A] trains in the Rockaways", ["A"],
                   [(ts(now - timedelta(hours=1)), ts(now + timedelta(hours=3)))], stops=["H04"])
        leg = ride("A", ["x0", "x1"])
        result = planned.annotate_trip({"options": [{"legs": [leg], "minutes": 20}]})
        self.assertFalse(result["options"][0]["disrupted_stops"])
        self.assertEqual(result["options"][0]["planned_work"][0]["affects"], "elsewhere")
