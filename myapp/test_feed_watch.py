"""IN-05: the weekly official-feed watch (scripts/feed_watch.py) reads service dates correctly."""
import datetime as dt
import importlib.util
import io
import zipfile
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

spec = importlib.util.spec_from_file_location("feed_watch", Path(__file__).resolve().parent.parent / "scripts" / "feed_watch.py")
feed_watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(feed_watch)


def gtfs(calendar="service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\nWK,1,1,1,1,1,0,0,20260101,20261114\n",
         dates=None, fares=False):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("calendar.txt", calendar)
        if dates:
            z.writestr("calendar_dates.txt", "service_id,date,exception_type\n" + dates)
        if fares:
            z.writestr("fare_attributes.txt", "fare_id,price,currency_type,payment_method,transfers\n1,3.00,USD,1,0\n")
    return buf.getvalue()


class FeedWatchTests(SimpleTestCase):
    TODAY = dt.date(2026, 12, 23)

    def run_check(self, raw):
        with mock.patch.object(feed_watch.urllib.request, "urlopen") as urlopen:
            urlopen.return_value.read.return_value = raw
            return feed_watch.check("PATH", "https://example.invalid/x.zip", self.TODAY)

    def test_expired_feed_says_so(self):
        self.assertIn("**expired** 2026-11-14", self.run_check(gtfs()))

    def test_added_dates_extend_the_end(self):
        line = self.run_check(gtfs(dates="WK,20270301,1\nWK,20270302,2\n", fares=True))
        self.assertIn("**current** until 2027-03-01", line)
        self.assertIn("fares: yes", line)

    def test_ends_within_two_weeks_is_not_ready(self):
        line = self.run_check(gtfs(calendar="service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\nWK,1,1,1,1,1,0,0,20260101,20270101\n"))
        self.assertIn("ends soon", line)

    def test_unreachable_never_raises(self):
        with mock.patch.object(feed_watch.urllib.request, "urlopen", side_effect=OSError("down")):
            self.assertIn("unreachable", feed_watch.check("PATH", "https://example.invalid/x.zip", self.TODAY))
