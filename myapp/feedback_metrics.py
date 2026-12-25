"""Aggregate report totals without loading report content."""
from datetime import datetime, time

from django.db.models import Count
from django.utils import timezone

from .models import Feedback


def feedback_by_kind(since):
    """Count from the start of the requested local date, inclusive."""
    start = timezone.make_aware(datetime.combine(since, time.min))
    counts = dict(
        Feedback.objects.filter(created_at__gte=start)
        .order_by()
        .values_list("kind")
        .annotate(total=Count("*"))
    )
    return {label: counts.get(kind, 0) for kind, label in Feedback.KINDS}
