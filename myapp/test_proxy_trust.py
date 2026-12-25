"""Proxy-header trust (MU-10): X-Forwarded-For counts only behind a known proxy.

On Render (RENDER=true, its proxy appends the address it saw) trust defaults
on, so a service not created from render.yaml still rate-limits per visitor
instead of sharing one bucket for the proxy address; TRUST_PROXY_HEADERS=0/1
overrides either way. Everywhere else the header is client input and must not
choose the apparent visitor address for rate limits or /admin/.
"""
from django.core.cache import cache
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings

from nyctransit.settings import _trust_proxy_headers

from . import geocode, middleware

FACTORY = RequestFactory()


class TrustDefaultTests(SimpleTestCase):
    def test_render_defaults_on_without_the_variable(self):
        # The live service was not created from render.yaml, so the variable
        # may be absent there; trust must still be on or every visitor
        # shares the proxy address's rate-limit bucket.
        self.assertTrue(_trust_proxy_headers({"RENDER": "true"}))

    def test_explicit_setting_wins_either_way(self):
        self.assertFalse(_trust_proxy_headers({"RENDER": "true", "TRUST_PROXY_HEADERS": "0"}))
        self.assertTrue(_trust_proxy_headers({"TRUST_PROXY_HEADERS": "1"}))

    def test_elsewhere_defaults_off(self):
        self.assertFalse(_trust_proxy_headers({}))
        self.assertFalse(_trust_proxy_headers({"TRUST_PROXY_HEADERS": "yes"}))


def request(**meta):
    return FACTORY.get("/", **meta)


@override_settings(TRUST_PROXY_HEADERS=False)
class TrustOffTests(SimpleTestCase):
    def test_forwarded_header_is_ignored(self):
        req = request(REMOTE_ADDR="198.51.100.2", HTTP_X_FORWARDED_FOR="10.0.0.1, 203.0.113.7")
        self.assertEqual(geocode.client_ip(req), "198.51.100.2")

    def test_spoofed_headers_share_one_rate_limit_bucket(self):
        cache.clear()
        spoofed = [request(REMOTE_ADDR="198.51.100.2", HTTP_X_FORWARDED_FOR=f"203.0.113.{i}")
                   for i in range(geocode.RATE_LIMIT + 1)]
        results = [geocode._over_limit(r) for r in spoofed]
        self.assertFalse(any(results[:-1]))
        self.assertTrue(results[-1])


@override_settings(TRUST_PROXY_HEADERS=True)
class TrustOnTests(SimpleTestCase):
    def test_last_forwarded_entry_counts(self):
        # The proxy appends the real address last; earlier entries are the client's.
        req = request(REMOTE_ADDR="10.0.0.9", HTTP_X_FORWARDED_FOR="10.0.0.1, 203.0.113.7")
        self.assertEqual(geocode.client_ip(req), "203.0.113.7")

    def test_no_forwarded_header_uses_remote_addr(self):
        self.assertEqual(geocode.client_ip(request(REMOTE_ADDR="198.51.100.2")), "198.51.100.2")

    def test_garbage_last_entry_falls_back_to_remote_addr(self):
        for garbage in ("not-an-ip", "999.1.1.1", "203.0.113.7:1234"):
            req = request(REMOTE_ADDR="198.51.100.2", HTTP_X_FORWARDED_FOR=f"10.0.0.1, {garbage}")
            self.assertEqual(geocode.client_ip(req), "198.51.100.2", garbage)

    def test_addresses_are_normalised(self):
        req = request(HTTP_X_FORWARDED_FOR="2001:0DB8:0000:0000:0000:0000:0000:0001")
        self.assertEqual(geocode.client_ip(req), "2001:db8::1")
        req = request(HTTP_X_FORWARDED_FOR="::ffff:203.0.113.7")
        self.assertEqual(geocode.client_ip(req), "203.0.113.7")


class BucketTests(SimpleTestCase):
    def test_ipv6_clients_bucket_by_64(self):
        a = request(REMOTE_ADDR="2001:db8:85a3:1234::1")
        b = request(REMOTE_ADDR="2001:db8:85a3:1234:ffff::99")
        other = request(REMOTE_ADDR="2001:db8:85a3:1235::1")
        self.assertEqual(geocode.client_ip_bucket(a), "2001:db8:85a3:1234::/64")
        self.assertEqual(geocode.client_ip_bucket(a), geocode.client_ip_bucket(b))
        self.assertNotEqual(geocode.client_ip_bucket(a), geocode.client_ip_bucket(other))
        # The exact address is still available for exact checks (admin allowlist).
        self.assertEqual(geocode.client_ip(a), "2001:db8:85a3:1234::1")

    def test_ipv4_bucket_is_the_address_and_unknown_is_question_mark(self):
        self.assertEqual(geocode.client_ip_bucket(request(REMOTE_ADDR="203.0.113.7")), "203.0.113.7")
        self.assertEqual(geocode.client_ip(request(REMOTE_ADDR="")), "?")
        self.assertEqual(geocode.client_ip_bucket(request(REMOTE_ADDR="")), "?")
        self.assertEqual(geocode.client_ip(request(REMOTE_ADDR="garbage")), "?")


class AdminGuardTrustTests(TestCase):
    """The allowlist and login throttle follow the same trust rule."""

    def setUp(self):
        cache.clear()

    def guard(self, allowed):
        guard = middleware.AdminGuardMiddleware(lambda req: HttpResponse())
        guard.allowed = allowed
        return guard

    @override_settings(TRUST_PROXY_HEADERS=False)
    def test_allowlist_cannot_be_spoofed_when_trust_is_off(self):
        from django.http import Http404

        guard = self.guard({"203.0.113.7"})
        req = FACTORY.get("/admin/", REMOTE_ADDR="198.51.100.2",
                          HTTP_X_FORWARDED_FOR="203.0.113.7")
        with self.assertRaises(Http404):
            guard(req)

    @override_settings(TRUST_PROXY_HEADERS=True)
    def test_allowlist_uses_proxy_appended_address_when_trust_is_on(self):
        guard = self.guard({"203.0.113.7"})
        req = FACTORY.get("/admin/", REMOTE_ADDR="10.0.0.9",
                          HTTP_X_FORWARDED_FOR="198.51.100.2, 203.0.113.7")
        guard(req)  # no Http404: the last (proxy-appended) entry is allowed
