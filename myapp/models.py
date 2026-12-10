from datetime import datetime, timezone as dt_timezone

from django.conf import settings
from django.db import models
from django.utils import timezone


def _to_datetime(epoch):
    return datetime.fromtimestamp(epoch, tz=dt_timezone.utc) if epoch is not None else None


class ServiceAlert(models.Model):
    """One live service alert published by the MTA (delay, reroute, planned work...)."""

    alert_id = models.CharField(max_length=200, unique=True)  # the MTA's own id
    alert_type = models.CharField(max_length=100, blank=True)  # e.g. "Delays"
    header = models.TextField()  # short headline
    description = models.TextField(blank=True)  # longer explanation
    routes = models.CharField(max_length=200, blank=True)  # affected lines, e.g. "A,C,E"
    start_time = models.DateTimeField(null=True, blank=True)  # earliest start (for sorting)
    end_time = models.DateTimeField(null=True, blank=True)  # latest end (for display)
    # EVERY time window the alert applies to: [[start_epoch, end_epoch], ...]
    # (planned work often lists many nights/weekends). None = open ended.
    periods = models.JSONField(default=list, blank=True)
    stops = models.JSONField(default=list, blank=True)  # GTFS stop ids the alert names (for boroughs / stations)
    fetched_at = models.DateTimeField(auto_now=True)  # when WE last saved it

    class Meta:
        ordering = ["-start_time", "alert_id"]

    def __str__(self):
        return f"[{self.routes}] {self.header[:60]}"

    @property
    def route_list(self):
        return [r for r in self.routes.split(",") if r]

    def _windows(self):
        """All (start, end) windows. Falls back to start_time/end_time for older saved rows."""
        if self.periods:
            return [(_to_datetime(s), _to_datetime(e)) for s, e in self.periods]
        if self.start_time or self.end_time:
            return [(self.start_time, self.end_time)]
        return []

    def is_active(self, now=None):
        """True while ANY of the alert's time windows is happening right now."""
        now = now or timezone.now()
        windows = self._windows()
        if not windows:
            return True  # no schedule given -> treat as in effect
        return any(
            (start is None or start <= now) and (end is None or end >= now)
            for start, end in windows
        )

    def is_upcoming(self, now=None):
        """Not happening now, but at least one window is still to come."""
        now = now or timezone.now()
        if self.is_active(now):
            return False
        return any(start is not None and start > now for start, _ in self._windows())

    def is_expired(self, now=None):
        """Every window is over."""
        now = now or timezone.now()
        return not self.is_active(now) and not self.is_upcoming(now)


class Favorite(models.Model):
    """A route or station a signed-in user saved (used by the Favorites feature)."""

    ROUTE = "route"
    STATION = "station"
    KIND_CHOICES = [(ROUTE, "Route"), (STATION, "Station")]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="favorites"
    )
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    name = models.CharField(max_length=100)  # "A" or "Times Sq-42 St"
    created_at = models.DateTimeField(auto_now_add=True)

    station_id = models.CharField(max_length=20, null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "kind", "name"], condition=models.Q(station_id__isnull=True), name="favorite_legacy_unique"),
            models.UniqueConstraint(fields=["user", "station_id"], condition=models.Q(station_id__isnull=False), name="favorite_station_unique"),
        ]

    def __str__(self):
        return f"{self.user} - {self.kind}: {self.name}"


class PushSubscription(models.Model):
    """One browser or phone that asked for alerts about its owner's saved lines."""

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions"
    )
    endpoint = models.URLField(max_length=1000, unique=True)  # the push service's address for this device
    p256dh = models.CharField(max_length=200)  # the device's public key (messages are encrypted to it)
    auth = models.CharField(max_length=100)  # the device's shared secret
    lang = models.CharField(max_length=5, default="en")
    # Status of each saved line when we last looked, e.g. {"A": "Delays"}. A push goes
    # out only when one of these changes, so nobody gets the same alert twice.
    last_statuses = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"{self.user} - {self.endpoint[:40]}"


class StatusSnapshot(models.Model):
    """Every line's status at one moment, kept so reliability can be measured over time.

    One row per sync (at most every few minutes), e.g. {"A": "Delays", "C": "Good Service"}.
    Rows older than SNAPSHOT_DAYS are pruned when new ones are written."""

    taken_at = models.DateTimeField(db_index=True)
    statuses = models.JSONField(default=dict)

    class Meta:
        ordering = ["-taken_at"]

    def __str__(self):
        return f"{self.taken_at:%Y-%m-%d %H:%M} ({len(self.statuses)} lines)"


class Feedback(models.Model):
    """A rider's report. No account, address or IP is stored; the trip only if they ticked the box."""

    KINDS = [
        ("route", "Incorrect route"), ("business", "Missing business or place"), ("entrance", "Wrong station entrance"),
        ("exit", "Wrong exit"), ("bus_stop", "Wrong bus stop"), ("arrival", "Inaccurate arrival time"),
        ("navigation", "Navigation problem"), ("accessibility", "Accessibility issue"), ("bug", "Something else / a bug"),
    ]
    kind = models.CharField(max_length=20, choices=KINDS)
    message = models.TextField(max_length=2000)
    page = models.CharField(max_length=200, blank=True)  # the path, without its query string
    lang = models.CharField(max_length=5, blank=True)
    journey = models.JSONField(null=True, blank=True)  # only with consent: from, to, the rides
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.message[:60]}"


class DailyCount(models.Model):
    """Privacy-conscious usage numbers: one counter per day and event name, nothing per person."""

    day = models.DateField(db_index=True)
    name = models.CharField(max_length=40)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        unique_together = [("day", "name")]
        ordering = ["-day", "name"]
