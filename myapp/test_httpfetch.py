import io
from django.test import SimpleTestCase
from .httpfetch import ResponseTooLarge, read_capped

class CappedReadTests(SimpleTestCase):
    def test_under_cap(self):
        self.assertEqual(read_capped(io.BytesIO(b"{}"), 10), b"{}")
    def test_over_cap_rejected(self):
        with self.assertRaises(ResponseTooLarge):
            read_capped(io.BytesIO(b"x" * 11), 10)
