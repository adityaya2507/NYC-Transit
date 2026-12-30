from django.test import TestCase


class HeadMetaTests(TestCase):
    def test_pages_include_pwa_open_graph_twitter_and_canonical_meta(self):
        for path in ("/", "/plan/?from=317&to=338", "/lines/", "/stations/"):
            with self.subTest(path=path):
                res = self.client.get(path)
                self.assertEqual(res.status_code, 200)
                html = res.content.decode("utf-8")
                self.assertIn('<meta name="mobile-web-app-capable" content="yes">', html)
                self.assertIn('<meta name="apple-mobile-web-app-status-bar-style" content="default">', html)
                self.assertIn('<meta property="og:site_name" content="NYC Transit Hub">', html)
                self.assertIn('<meta property="og:type" content="website">', html)
                self.assertIn('<meta name="twitter:card" content="summary">', html)
                self.assertIn("icons/icon-512.png", html)
                clean_path = path.split("?", 1)[0]
                self.assertIn(f'<link rel="canonical" href="http://testserver{clean_path}">', html)
                self.assertIn(f'<meta property="og:url" content="http://testserver{clean_path}">', html)
