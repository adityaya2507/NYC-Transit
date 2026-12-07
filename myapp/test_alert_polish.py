"""Express routes fold into their main line; station notices don't change a line's status."""
import time
from unittest.mock import patch

from django.test import TestCase

from .mta import parse_alerts, route_statuses, save_alerts


def entity(alert_id, routes, alert_type, header="Something is happening"):
    now = int(time.time())
    return {
        "id": alert_id,
        "alert": {
            "active_period": [{"start": now - 600, "end": now + 3600}],
            "informed_entity": [{"route_id": r} for r in routes],
            "transit_realtime.mercury_alert": {"alert_type": alert_type},
            "header_text": {"translation": [{"text": header, "language": "en"}]},
        },
    }


class AlertPolishTests(TestCase):
    def load(self, *entities):
        save_alerts(parse_alerts({"entity": list(entities)}))
        return route_statuses()

    def test_express_routes_fold_into_main_line(self):
        parsed = parse_alerts({"entity": [entity("a1", ["6", "6X", "7X", "FX"], "Delays")]})
        self.assertEqual(parsed[0]["routes"], "6,7,F")

        statuses = self.load(entity("a1", ["6X"], "Delays"))
        self.assertEqual(statuses["6"]["status"], "Delays")
        self.assertNotIn("6X", statuses)

    def test_station_notice_does_not_change_status(self):
        statuses = self.load(entity("n1", ["E", "F"], "Station Notice", "Madison Av side is exit only"))
        self.assertEqual(statuses["E"]["status"], "Good Service")
        self.assertEqual(statuses["E"]["notices"], 1)
        self.assertEqual(statuses["E"]["alerts"], 0)

    def test_station_notice_never_hides_a_real_problem(self):
        statuses = self.load(
            entity("n1", ["F"], "Station Notice", "Entrance closed"),
            entity("d1", ["F"], "Delays", "Door problem at Queens Plaza"),
        )
        self.assertEqual(statuses["F"]["status"], "Delays")
        self.assertEqual(statuses["F"]["notices"], 1)

    # The alerts API normally refreshes from the live MTA feed first; switch that off so the
    # test only sees the alert it created (on GitHub's runner the real feed is reachable).
    @patch("myapp.views.sync_alerts", side_effect=OSError("offline in tests"))
    def test_station_notices_still_listed_for_the_line(self, _):
        self.load(entity("n1", ["E"], "Station Notice", "Entrance closed"))
        alerts = self.client.get("/api/alerts/?route=E").json()["alerts"]
        self.assertEqual([a["type"] for a in alerts], ["Station Notice"])


class BulkSaveTests(TestCase):
    """Saving hundreds of alerts must take a handful of queries, not one per alert."""

    def test_saving_many_alerts_uses_few_queries(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext

        from .models import ServiceAlert

        first = [entity(f"a{i}", ["A"], "Delays", f"Alert {i}") for i in range(300)]
        with CaptureQueriesContext(connection) as ctx:
            save_alerts(parse_alerts({"entity": first}))
        self.assertEqual(ServiceAlert.objects.count(), 300)
        self.assertLess(len(ctx.captured_queries), 15)
        # Next refresh: 10 change, 50 disappear, 5 are new.
        second = [entity(f"a{i}", ["A"], "Delays", f"Alert {i}{' (updated)' if i < 10 else ''}") for i in range(250)]
        second += [entity(f"new{i}", ["C"], "Planned - Reroute") for i in range(5)]
        with CaptureQueriesContext(connection) as ctx:
            save_alerts(parse_alerts({"entity": second}))
        self.assertLess(len(ctx.captured_queries), 15)
        self.assertEqual(ServiceAlert.objects.count(), 255)
        self.assertEqual(ServiceAlert.objects.get(alert_id="a3").header, "Alert 3 (updated)")
        self.assertFalse(ServiceAlert.objects.filter(alert_id="a299").exists())
        self.assertEqual(route_statuses()["C"]["status"], "Planned - Reroute")
