"""IN-14 offline stage 1: the service worker fetches street-map tiles itself. A worker runs under the
CSP of its own script response; /sw.js is served without one today (the middleware sets CSP on HTML
only). If it ever gets one, its connect-src must allow the tile hosts, or every map tile would fail
to load, online too."""
import re
from pathlib import Path

from django.test import TestCase

SW = Path(__file__).resolve().parent / "static" / "myapp" / "sw.js"


class TileFetchAllowedTest(TestCase):
    def test_the_worker_may_fetch_every_tile_host_it_handles(self):
        response = self.client.get("/sw.js")
        self.assertEqual(response.status_code, 200)
        policy = response.get("Content-Security-Policy")
        if policy is None:
            return  # no policy on the worker: its fetches aren't restricted
        connect = next((p.split()[1:] for p in policy.split("; ") if p.split()[0] in ("connect-src", "default-src")), [])
        hosts = re.search(r"const TILE_HOSTS = \[([^\]]*)\]", SW.read_text()).group(1)
        for host in re.findall(r'"([^"]+)"', hosts):
            self.assertIn(f"https://{host}", connect)

    def test_the_worker_handles_the_tile_hosts_the_maps_use(self):
        hosts = re.search(r"const TILE_HOSTS = \[([^\]]*)\]", SW.read_text()).group(1)
        static = SW.parent
        for name in ("map.js", "walk.js", "station-page.js"):
            url = re.search(r'const TILE_URL = "https://([^/]+)/', (static / name).read_text()).group(1)
            self.assertIn(f'"{url}"', hosts, name)
