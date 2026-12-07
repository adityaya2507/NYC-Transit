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
