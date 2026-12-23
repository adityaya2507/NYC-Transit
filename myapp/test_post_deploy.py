"""IN-15: the post-deploy smoke test, on top of deploy_check's version check (network faked)."""
import importlib.util
import json
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

from myapp import deploy_check

spec = importlib.util.spec_from_file_location("post_deploy_check", Path(__file__).resolve().parent.parent / "scripts" / "post_deploy_check.py")
pdc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pdc)
SHA = "abc1234def5678"
NEWER = "fedcba9876543"


def fake_get(page_status=200, options=2):
    def get(url, timeout=60):
        if "/api/trip/" in url:
            return 200, json.dumps({"options": [{}] * options, "basis": "timetable"}).encode(), 50
        return page_status, b"<html>", 20
    return get


class PostDeployTests(SimpleTestCase):
    def test_live_and_healthy_passes(self):
        with mock.patch.object(pdc, "classify", return_value=(deploy_check.MATCH, "abc1234")), mock.patch.object(pdc, "get", fake_get()):
            self.assertEqual(pdc.main(["--site", "https://live.example", "--sha", SHA]), 0)

    def test_a_broken_page_or_empty_trip_fails_with_rollback_advice(self):
        for get in (fake_get(page_status=500), fake_get(options=0)):
            with mock.patch.object(pdc, "classify", return_value=(deploy_check.MATCH, "abc1234")), mock.patch.object(pdc, "get", get), \
                    mock.patch("builtins.print") as printed:
                self.assertEqual(pdc.main(["--site", "https://live.example", "--sha", SHA]), 1)
            self.assertIn("Roll back", printed.call_args[0][0])

    def test_not_live_yet_passes_with_nothing_to_roll_back(self):
        with mock.patch.object(pdc, "classify", return_value=(deploy_check.BEHIND, "0000000")), mock.patch.object(pdc, "get") as get, \
                mock.patch("builtins.print") as printed:
            self.assertEqual(pdc.main(["--site", "https://live.example", "--sha", SHA]), 0)
        get.assert_not_called()
        self.assertNotIn("Roll back", printed.call_args[0][0])

    def test_a_newer_live_build_is_superseded_and_never_rolled_back(self):
        checked = mock.Mock(return_value=(deploy_check.MISMATCH, NEWER[:7]))
        outcome, _ = pdc.classify("https://live.example", SHA, 0, check=checked, is_ancestor=lambda older, newer: True)
        self.assertEqual(outcome, pdc.SUPERSEDED)
        with mock.patch.object(pdc, "classify", return_value=(pdc.SUPERSEDED, NEWER[:7])), mock.patch.object(pdc, "get", fake_get(page_status=500)), \
                mock.patch("builtins.print") as printed:
            self.assertEqual(pdc.main(["--site", "https://live.example", "--sha", SHA]), 1)
        self.assertNotIn("Roll back", printed.call_args[0][0])

    def test_a_foreign_commit_is_a_mismatch_not_superseded(self):
        checked = mock.Mock(return_value=(deploy_check.MISMATCH, NEWER[:7]))
        outcome, _ = pdc.classify("https://live.example", SHA, 0, check=checked, is_ancestor=lambda older, newer: False)
        self.assertEqual(outcome, deploy_check.MISMATCH)

    def test_the_version_is_validated_by_deploy_check(self):
        # deploy_check.check cleans the version (7-40 hex digits), so junk reads as unknown, not as a match.
        outcome, version = deploy_check.check("https://live.example", SHA, 0, fetch=lambda url: "a", is_ancestor=lambda a, b: False,
                                              log=lambda *_: None)
        self.assertEqual((outcome, version), (deploy_check.UNKNOWN, None))
        self.assertEqual(pdc.main(["--site", "https://live.example", "--sha", "a"]), 2)

    def test_the_workflow_never_runs_on_push(self):
        text = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "post-deploy.yml").read_text()
        self.assertNotIn("push:", text)
        self.assertNotIn("workflow_run:", text)
