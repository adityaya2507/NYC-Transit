from datetime import timedelta

from django.test import TestCase
from django.utils import timezone

from myapp import reliability
from myapp.models import StatusSnapshot


def statuses(**by_route):
    return {r: {"status": s} for r, s in by_route.items()}


class ReliabilityTests(TestCase):
    def test_snapshots_are_spaced_and_pruned(self):
        now = timezone.now()
        StatusSnapshot.objects.create(taken_at=now - timedelta(days=reliability.SNAPSHOT_DAYS + 1), statuses={"A": "Delays"})
        self.assertTrue(reliability.record(statuses(A="Good Service"), now))
        self.assertFalse(reliability.record(statuses(A="Delays"), now + timedelta(minutes=1)))  # too soon
        self.assertTrue(reliability.record(statuses(A="Delays"), now + reliability.SNAPSHOT_EVERY))
        self.assertEqual(StatusSnapshot.objects.count(), 2)  # the 91-day-old one is gone

    def test_summary_shares(self):
        now = timezone.now()
        for i, (a, l) in enumerate([("Good Service", "Planned - Reroute")] * 6 + [("Delays", "Good Service")] * 2):
            StatusSnapshot.objects.create(taken_at=now - timedelta(minutes=10 * i), statuses={"A": a, "L": l})
        data = reliability.summary(days=7, now=now)
        self.assertEqual(data["snapshots"], 8)
        self.assertFalse(data["enough"])  # under an hour of data isn't a statistic yet
        self.assertEqual(data["lines"]["A"]["problem_share"], 0.25)
        self.assertEqual(data["lines"]["L"]["planned_share"], 0.75)
        self.assertEqual(data["lines"]["L"]["problem_share"], 0.0)

    def test_api(self):
        reliability.record(statuses(A="Delays"))
        data = self.client.get("/api/reliability/", {"days": "abc"}).json()
        self.assertEqual(data["days"], 30)
        self.assertIn("A", data["lines"])
        self.assertIn("method", data)


class RepeatedHourTests(TestCase):
    """CX-42: on 1 Nov 2026 New York's 01:00 happens twice (EDT, then EST)."""

    def rows(self):
        from datetime import datetime, timezone as dt_timezone
        rows = []
        for hour, status in ((5, "Delays"), (6, "Good Service")):  # 01:00 EDT, then 01:00 EST
            for minute in (0, 5, 10):
                rows.append((datetime(2026, 11, 1, hour, minute, tzinfo=dt_timezone.utc), {"A": status}))
        return rows

    def test_each_physical_hour_keeps_its_samples(self):
        points = reliability.series(self.rows(), "hour", "A")
        self.assertEqual([(p["t"], p["n"], p["line"]) for p in points], [
            ("2026-11-01T01:00:00-04:00", 3, 1.0),
            ("2026-11-01T01:00:00-05:00", 3, 0.0),
        ])

    def test_the_day_is_still_one_local_day(self):
        points = reliability.series(self.rows(), "day", "A")
        self.assertEqual([(p["t"], p["n"], p["line"]) for p in points], [("2026-11-01T00:00:00-04:00", 6, 0.5)])

    def test_spring_forward_hours_in_order(self):
        from datetime import datetime, timezone as dt_timezone
        rows = [(datetime(2026, 3, 8, h, m, tzinfo=dt_timezone.utc), {"A": "Good Service"}) for h in (6, 7) for m in (0, 5, 10)]
        self.assertEqual([p["t"] for p in reliability.series(rows, "hour", "A")],
                         ["2026-03-08T01:00:00-05:00", "2026-03-08T03:00:00-04:00"])
