"""MU-02: unit tests for the search-suite threshold gate (e2e/search_suite.py).

The suite itself needs a browser and live providers; the gate is pure Python and is
loaded by path so CI covers the floors without either.
"""
import contextlib
import importlib.util
import io
import json
import sys
import types
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

SUITE_PATH = Path(__file__).resolve().parent.parent / "e2e" / "search_suite.py"
CASES_PATH = SUITE_PATH.with_name("search_cases.json")
_spec = importlib.util.spec_from_file_location("search_suite", SUITE_PATH)
search_suite = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(search_suite)


def rows(n=100, first=90, top5=97, group="station", ms=300, problems=0):
    out = []
    for i in range(n):
        out.append({"q": f"q{i}", "group": group, "ms": ms,
                    "status": "error" if i < problems else "ok", "degraded": "",
                    "first": i < first, "top5": i < top5, "top": ""})
    return out


def fake_playwright(browser_rows=None, forbidden=False):
    """A stand-in playwright.sync_api module: no browser, no network."""
    sync_api = types.ModuleType("playwright.sync_api")
    if forbidden:
        sync_api.sync_playwright = mock.Mock(
            side_effect=AssertionError("browser opened for an invalid selection"))
    else:
        page = mock.Mock()
        page.evaluate.return_value = browser_rows
        browser = mock.Mock()
        browser.new_page.return_value = page
        playwright = mock.Mock()
        playwright.chromium.launch.return_value = browser
        manager = mock.MagicMock()
        manager.__enter__.return_value = playwright
        manager.__exit__.return_value = False
        sync_api.sync_playwright = mock.Mock(return_value=manager)
    package = types.ModuleType("playwright")
    package.sync_api = sync_api
    return {"playwright": package, "playwright.sync_api": sync_api}


def run_main(argv, browser_rows=None, forbidden=False):
    stdout, stderr = io.StringIO(), io.StringIO()
    modules = fake_playwright(browser_rows, forbidden=forbidden)
    with mock.patch.dict(sys.modules, modules), \
            contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
        code = search_suite.main(argv)
    return code, stdout.getvalue(), stderr.getvalue()


class GateTests(SimpleTestCase):
    def test_passing_run_passes(self):
        verdict, failures = search_suite.evaluate_gate(rows())
        self.assertEqual(verdict, "pass", failures)

    def test_accuracy_floors_fail(self):
        verdict, failures = search_suite.evaluate_gate(rows(first=70, top5=85))
        self.assertEqual(verdict, "fail")
        self.assertTrue(any("top-five" in f for f in failures))
        self.assertTrue(any("first-result" in f for f in failures))

    def test_provider_outage_is_invalid_not_failed(self):
        verdict, _ = search_suite.evaluate_gate(rows(first=0, top5=0, problems=20))
        self.assertEqual(verdict, "invalid")

    def test_coordinates_excluded_from_headline(self):
        mixed = rows() + rows(n=50, first=0, top5=0, group="coordinates")
        verdict, failures = search_suite.evaluate_gate(mixed)
        self.assertEqual(verdict, "pass", failures)
        self.assertEqual(search_suite.summarise(mixed)["n"], 100)

    def test_negative_group_floor_applies_below_group_minimum(self):
        mixed = rows() + rows(n=20, first=10, top5=10, group="negative")
        verdict, failures = search_suite.evaluate_gate(mixed)
        self.assertEqual(verdict, "fail")
        self.assertTrue(any(f.startswith("negative") for f in failures))

    def test_latency_floors_only_when_cold(self):
        slow = rows(ms=4000)
        self.assertEqual(search_suite.evaluate_gate(slow, cache="warm")[0], "pass")
        verdict, failures = search_suite.evaluate_gate(slow, cache="cold")
        self.assertEqual(verdict, "fail")
        self.assertTrue(any("latency" in f for f in failures))

    def test_baseline_regression_fails(self):
        baseline = {"summary_stats": search_suite.summarise(rows(first=95, top5=99))}
        verdict, failures = search_suite.evaluate_gate(rows(first=90), baseline=baseline)
        self.assertEqual(verdict, "fail")
        self.assertTrue(any("baseline" in f for f in failures))

    def test_sample_is_stratified_and_deterministic(self):
        cases = json.loads(CASES_PATH.read_text())["cases"]
        a = search_suite.select_cases(cases, sample=60)
        b = search_suite.select_cases(cases, sample=60)
        self.assertEqual(a, b)
        self.assertLessEqual(len(a), 60)
        self.assertGreater(len({c[4] for c in a}), 10)

    def test_group_filter(self):
        cases = json.loads(CASES_PATH.read_text())["cases"]
        picked = search_suite.select_cases(cases, group="negative")
        self.assertTrue(picked)
        self.assertTrue(all(c[4] == "negative" for c in picked))

    def test_sample_must_be_positive(self):
        cases = json.loads(CASES_PATH.read_text())["cases"]
        for sample in (0, -1):
            with self.subTest(sample=sample):
                with self.assertRaises(ValueError):
                    search_suite.select_cases(cases, sample=sample)
                code, _, stderr = run_main(
                    ["https://example.invalid", "--sample", str(sample), "--gate"],
                    forbidden=True)
                self.assertEqual(code, 2)
                self.assertIn("Gate: invalid", stderr)
                self.assertIn("--sample must be a positive", stderr)

    def test_sample_covers_every_group(self):
        cases = json.loads(CASES_PATH.read_text())["cases"]
        all_groups = {c[4] for c in cases}
        for sample in (len(all_groups), 50, 60, 100):
            with self.subTest(sample=sample):
                picked = search_suite.select_cases(cases, sample=sample)
                self.assertEqual(len(picked), sample)
                self.assertEqual({c[4] for c in picked}, all_groups)

    def test_sample_below_group_count_covers_distinct_groups(self):
        cases = json.loads(CASES_PATH.read_text())["cases"]
        picked = search_suite.select_cases(cases, sample=10)
        self.assertEqual(len(picked), 10)
        self.assertEqual(len({c[4] for c in picked}), 10)

    def test_unknown_group_rejected_before_browser(self):
        code, _, stderr = run_main(
            ["https://example.invalid", "--group", "absent", "--gate"],
            forbidden=True)
        self.assertEqual(code, 2)
        self.assertIn("Gate: invalid", stderr)
        self.assertIn("unknown group 'absent'", stderr)

    def test_coordinates_only_rejected_before_browser(self):
        code, _, stderr = run_main(
            ["https://example.invalid", "--group", "coordinates", "--gate"],
            forbidden=True)
        self.assertEqual(code, 2)
        self.assertIn("Gate: invalid", stderr)
        self.assertIn("no headline cases", stderr)

    def test_empty_browser_result_is_invalid_not_a_crash(self):
        code, stdout, _ = run_main(
            ["https://example.invalid", "--gate"], browser_rows=[])
        self.assertEqual(code, 2)
        self.assertIn("First result right: n/a", stdout)
        self.assertIn("Gate: invalid", stdout)

    def test_coordinate_only_browser_result_is_invalid_not_a_crash(self):
        code, stdout, _ = run_main(
            ["https://example.invalid", "--gate"],
            browser_rows=rows(n=2, first=2, top5=2, group="coordinates"))
        self.assertEqual(code, 2)
        self.assertIn("First result right: n/a", stdout)
        self.assertIn("Gate: invalid", stdout)


class CasesFileTests(SimpleTestCase):
    def test_cases_are_well_formed_and_unique(self):
        suite = json.loads(CASES_PATH.read_text())
        seen = set()
        for case in suite["cases"]:
            query, key, lat, lon, group = case[:5]
            if len(case) > 5:  # per-case radius override, never wider than the suite's
                self.assertTrue(0 < case[5] <= suite["radius_km"], query)
            self.assertNotIn(query.lower(), seen, query)
            seen.add(query.lower())
            if group == "negative":
                self.assertEqual(key, "")
                self.assertIsNone(lat)
                self.assertIsNone(lon)
            else:
                self.assertTrue(key, query)
                if lat is not None:
                    self.assertTrue(40.3 < lat < 41.1, query)
                    self.assertTrue(-74.4 < lon < -73.5, query)
        self.assertGreaterEqual(len(suite["cases"]), 769)


class MatcherFixtureTests(SimpleTestCase):
    """Codex's #175 review: the matcher must not credit the wrong line's stop."""

    def case(self, query):
        suite = json.loads(CASES_PATH.read_text())
        return suite, next(c for c in suite["cases"] if c[0] == query)

    def test_wrong_line_stop_fails_and_right_stop_passes(self):
        suite, case = self.case("96 St station Q")
        # The 96 St stop on the 6, 362 m from the Q anchor: same key, wrong line.
        self.assertFalse(search_suite.is_right(
            "96 St", "6 train", "", 40.7857, -73.9511, case, suite["radius_km"]))
        self.assertTrue(search_suite.is_right(
            "96 St", "Q train", "", case[2], case[3], case, suite["radius_km"]))

    def test_penn_station_anchors_are_on_the_named_lines(self):
        _suite, seventh = self.case("Penn Station 34 St 7 Av")
        _suite, eighth = self.case("34 St-Penn Station A C E")
        self.assertLess(seventh[2], eighth[2])  # 1/2/3 station is south of the A/C/E complex

    def test_negative_cases_name_somewhere_outside_the_nyc_box(self):
        suite = json.loads(CASES_PATH.read_text())
        queries = [c[0] for c in suite["cases"] if c[4] == "negative"]
        # Valley Stream (Green Acres) is inside NYC_BBOX's rectangle, so a
        # correct suburban result there would count as an NYC false positive.
        self.assertNotIn("Walmart Valley Stream", queries)
