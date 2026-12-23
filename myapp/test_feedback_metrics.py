from datetime import UTC, date, datetime, timedelta

from django.test import TestCase
from django.utils import timezone

from .feedback_metrics import feedback_by_kind
from .models import Feedback


class FeedbackMetricsTests(TestCase):
    def test_empty(self):
        with self.assertNumQueries(1):
            self.assertEqual(feedback_by_kind(date.today()), dict.fromkeys(dict(Feedback.KINDS).values(), 0))

    @timezone.override("America/New_York")
    def test_local_midnight_after_both_clock_changes(self):
        for day, hour in [(date(2027, 3, 15), 4), (date(2027, 11, 8), 5)]:
            with self.subTest(day=day):
                start = datetime.combine(day, datetime.min.time(), UTC).replace(hour=hour)
                for offset, kind in [(-1, "route"), (0, "route"), (1, "route"), (2, "exit")]:
                    item = Feedback.objects.create(kind=kind, message="fixture")
                    Feedback.objects.filter(pk=item.pk).update(created_at=start + timedelta(seconds=offset))
                with self.assertNumQueries(1):
                    result = feedback_by_kind(day)
                self.assertEqual(result["Incorrect route"], 2)
                self.assertEqual(result["Wrong exit"], 1)
                self.assertEqual(list(result), list(dict(Feedback.KINDS).values()))
                self.assertEqual(sum(result.values()), 3)
