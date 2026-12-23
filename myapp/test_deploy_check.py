"""CL-01: the production-vs-main version check (myapp/deploy_check.py). No network."""

import shutil
import subprocess
from unittest import mock, skipUnless

from django.test import SimpleTestCase

from myapp import deploy_check as dc

MAIN_SHA = "e745910d3c0f1b2a4c5d6e7f8091a2b3c4d5e6f7"
OLD_SHA = "7f51d9b"


def ancestor_of_main(older, newer):
    return older.startswith(OLD_SHA)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class CompareTests(SimpleTestCase):
    def test_same_commit_matches_on_the_short_sha(self):
        self.assertEqual(dc.compare(MAIN_SHA[:7], MAIN_SHA, ancestor_of_main), dc.MATCH)

    def test_match_ignores_case_and_spaces(self):
        self.assertEqual(dc.compare(" E745910 ", MAIN_SHA, ancestor_of_main), dc.MATCH)

    def test_older_main_commit_is_behind(self):
        self.assertEqual(dc.compare(OLD_SHA, MAIN_SHA, ancestor_of_main), dc.BEHIND)

    def test_commit_outside_main_is_a_mismatch(self):
        self.assertEqual(dc.compare("abc1234", MAIN_SHA, ancestor_of_main), dc.MISMATCH)

    def test_missing_version_is_unknown(self):
        for version in (None, ""):
            self.assertEqual(dc.compare(version, MAIN_SHA, ancestor_of_main), dc.UNKNOWN)


class UntrustedHealthTests(SimpleTestCase):
    """Muse's review on PR #12: odd health output fails closed as "unknown", never crashes."""

    def test_non_string_or_junk_versions_are_unknown(self):
        for version in (123, ["e745910"], {"sha": "e745910"}, True, "e745910\n::error::x", "not-a-sha", "e7459"):
            with self.subTest(version=version):
                self.assertEqual(dc.compare(version, MAIN_SHA, ancestor_of_main), dc.UNKNOWN)

    def test_full_sha_still_matches(self):
        self.assertEqual(dc.compare(MAIN_SHA.upper(), MAIN_SHA, ancestor_of_main), dc.MATCH)

    def test_annotation_text_cannot_start_a_new_command(self):
        escaped = dc.escape_annotation("a\n::error::b\r100%")
        self.assertNotIn("\n", escaped)
        self.assertNotIn("\r", escaped)
        self.assertEqual(escaped, "a%0A::error::b%0D100%25")

    def test_site_urls(self):
        for url in ("https://nyc-transit-hub-bwtw.onrender.com", "http://127.0.0.1:8000", "http://localhost"):
            self.assertTrue(dc.valid_site_url(url), url)
        for url in ("http://example.com", "file:///etc/passwd", "ftp://x.test", "https://", "https://u:p@x.test", "x.test"):
            self.assertFalse(dc.valid_site_url(url), url)

    def test_bad_arguments_are_refused(self):
        bad = [["--wait-minutes", "nan"], ["--wait-minutes", "inf"], ["--wait-minutes", "-1"],
               ["--wait-minutes", str(dc.MAX_WAIT_MINUTES + 1)], ["--site", "http://example.com"],
               ["--site", "file:///etc/passwd"]]
        for extra in bad:
            with self.subTest(extra=extra), mock.patch.object(dc, "check") as check, \
                    mock.patch("sys.stderr"), self.assertRaises(SystemExit):
                dc.main(["--expected", MAIN_SHA] + extra)
            check.assert_not_called()
        with mock.patch.object(dc, "check") as check, mock.patch("sys.stderr"), self.assertRaises(SystemExit):
            dc.main(["--expected", "main; rm -rf /"])
        check.assert_not_called()


class CheckTests(SimpleTestCase):
    def run_check(self, responses, wait_minutes=10):
        clock = FakeClock()
        replies = iter(responses)

        def fetch(_site):
            reply = next(replies)
            if isinstance(reply, Exception):
                raise reply
            return reply

        logs = []
        outcome = dc.check("https://example.test", MAIN_SHA, wait_minutes, fetch=fetch,
                           is_ancestor=ancestor_of_main, sleep=clock.sleep, clock=clock, log=logs.append)
        return outcome, clock.now, logs

    def test_match_returns_at_once(self):
        (outcome, version), waited, _ = self.run_check([MAIN_SHA[:7]])
        self.assertEqual((outcome, version, waited), (dc.MATCH, MAIN_SHA[:7], 0))

    def test_waits_through_a_cold_start_and_the_old_version(self):
        responses = [OSError("502 waking up"), OLD_SHA, OLD_SHA, MAIN_SHA[:7]]
        (outcome, _), waited, logs = self.run_check(responses)
        self.assertEqual(outcome, dc.MATCH)
        self.assertEqual(waited, 3 * dc.RETRY_DELAY_SECONDS)
        self.assertIn("Health not readable yet", logs[0])

    def test_mismatch_stops_without_waiting(self):
        (outcome, _), waited, _ = self.run_check(["abc1234"])
        self.assertEqual((outcome, waited), (dc.MISMATCH, 0))

    def test_still_behind_when_the_wait_runs_out(self):
        (outcome, version), waited, _ = self.run_check([OLD_SHA] * 100, wait_minutes=2)
        self.assertEqual((outcome, version), (dc.BEHIND, OLD_SHA))
        self.assertLessEqual(waited, 2 * 60)

    def test_down_when_health_never_answers(self):
        (outcome, _), _, _ = self.run_check([ValueError("not JSON")] * 100, wait_minutes=1)
        self.assertEqual(outcome, dc.DOWN)

    def test_zero_wait_reads_once(self):
        (outcome, _), waited, _ = self.run_check([OLD_SHA], wait_minutes=0)
        self.assertEqual((outcome, waited), (dc.BEHIND, 0))


class MainTests(SimpleTestCase):
    def run_main(self, outcome, version=OLD_SHA):
        with mock.patch.object(dc, "check", return_value=(outcome, version)), \
                mock.patch.dict("os.environ", {"GITHUB_ACTIONS": "true", "GITHUB_STEP_SUMMARY": ""}), \
                mock.patch("builtins.print") as printed:
            code = dc.main(["--expected", MAIN_SHA, "--site", "https://example.test/"])
        return code, " ".join(str(c.args[0]) for c in printed.call_args_list)

    def test_exit_codes_and_annotations(self):
        cases = {dc.MATCH: (0, "::notice"), dc.BEHIND: (0, "::warning"), dc.MISMATCH: (1, "::error"),
                 dc.UNKNOWN: (1, "::error"), dc.DOWN: (1, "::error")}
        for outcome, (code, annotation) in cases.items():
            with self.subTest(outcome=outcome):
                got_code, output = self.run_main(outcome)
                self.assertEqual(got_code, code)
                self.assertIn(annotation, output)

    def test_behind_message_points_at_the_manual_deploy(self):
        _, output = self.run_main(dc.BEHIND)
        self.assertIn("BUG-07", output)
        self.assertIn("deploy-and-rollback.md", output)


class FetchTests(SimpleTestCase):
    def fake_response(self, body):
        response = mock.MagicMock()
        response.__enter__.return_value.read.return_value = body
        return response

    def test_reads_the_version_from_health(self):
        with mock.patch("urllib.request.urlopen", return_value=self.fake_response(b'{"version": "e745910"}')) as op:
            self.assertEqual(dc.fetch_version("https://example.test/"), "e745910")
        self.assertEqual(op.call_args.args[0].full_url, "https://example.test/api/health/")

    def test_null_version_is_none(self):
        with mock.patch("urllib.request.urlopen", return_value=self.fake_response(b'{"version": null}')):
            self.assertIsNone(dc.fetch_version("https://example.test"))

    def test_oversized_body_raises_value_error(self):
        body = b'{"version": "e745910", "pad": "' + b"x" * dc.MAX_HEALTH_BYTES + b'"}'
        response = mock.MagicMock()
        response.__enter__.return_value.read.side_effect = lambda n=-1: body[:n] if n >= 0 else body
        with mock.patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(ValueError):
                dc.fetch_version("https://example.test")

    def test_non_json_raises_value_error(self):
        with mock.patch("urllib.request.urlopen", return_value=self.fake_response(b"<html>waking up</html>")):
            with self.assertRaises(ValueError):
                dc.fetch_version("https://example.test")


@skipUnless(shutil.which("git"), "git not installed")
class GitAncestryTests(SimpleTestCase):
    """Against this repository's own history (CI checks out with fetch-depth 0)."""

    def setUp(self):
        head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
        parent = subprocess.run(["git", "rev-parse", "HEAD~1"], capture_output=True, text=True)
        if head.returncode or parent.returncode:
            self.skipTest("needs a git checkout with at least two commits")
        self.head, self.parent = head.stdout.strip(), parent.stdout.strip()

    def test_parent_is_an_ancestor_by_short_sha(self):
        self.assertTrue(dc.git_is_ancestor(self.parent[:7], self.head))

    def test_head_is_not_an_ancestor_of_its_parent(self):
        self.assertFalse(dc.git_is_ancestor(self.head[:7], self.parent))

    def test_unknown_commit_is_not_an_ancestor(self):
        self.assertFalse(dc.git_is_ancestor("0000000", self.head))


class WorkflowTriggerTests(SimpleTestCase):
    """IN-18: Render deploys a commit only after every check run on it passes, so this workflow must never
    attach a run to main by itself (push, schedule or workflow_run)."""

    def test_the_version_check_runs_by_hand_only(self):
        from pathlib import Path
        text = (Path(__file__).resolve().parent.parent / ".github" / "workflows" / "deploy-check.yml").read_text()
        on = text.split("\non:", 1)[1].split("\npermissions:", 1)[0]
        self.assertIn("workflow_dispatch", on)
        for trigger in ("push:", "schedule:", "workflow_run:", "pull_request"):
            self.assertNotIn(trigger, on)
        self.assertIn("cancel-in-progress: false", text)
