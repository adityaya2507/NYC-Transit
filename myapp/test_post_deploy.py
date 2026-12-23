"""IN-15: the post-deploy check waits for the pushed commit and smoke-tests the live site (network faked)."""
import importlib.util
import json
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

spec = importlib.util.spec_from_file_location("post_deploy_check", Path(__file__).resolve().parent.parent / "scripts" / "post_deploy_check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)
SHA = "abc1234def5678"


def fake_get(version="abc1234", page_status=200, options=2):
    def get(url, timeout=60):
        if url.endswith("/api/health/"):
            return 200, json.dumps({"version": version}).encode(), 5
        if "/api/trip/" in url:
            return 200, json.dumps({"options": [{}] * options, "basis": "timetable"}).encode(), 50
        return page_status, b"<html>", 20
    return get


class PostDeployTests(SimpleTestCase):
    def run_main(self, get, minutes="1"):
        with mock.patch.object(check, "get", get), mock.patch.object(check.time, "sleep"), \
                mock.patch("sys.argv", ["x", "--base", "https://live.example", "--sha", SHA, "--minutes", minutes]):
            return check.main()

    def test_live_and_healthy_passes(self):
        self.assertEqual(self.run_main(fake_get()), 0)

    def test_old_version_never_matching_fails(self):
        with mock.patch.object(check.time, "time", side_effect=[0, 0, 10_000]):
            self.assertEqual(self.run_main(fake_get(version="0000000")), 1)

    def test_a_broken_page_or_empty_trip_fails(self):
        self.assertEqual(self.run_main(fake_get(page_status=500)), 1)
        self.assertEqual(self.run_main(fake_get(options=0)), 1)
