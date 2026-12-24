"""MU-02: unit tests for the search-suite threshold gate (e2e/search_suite.py).

The suite itself needs a browser and live providers; the gate is pure Python and is
loaded by path so CI covers the floors without either.
"""
import importlib.util
import json
from pathlib import Path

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


class CasesFileTests(SimpleTestCase):
    def test_cases_are_well_formed_and_unique(self):
        suite = json.loads(CASES_PATH.read_text())
        seen = set()
        for query, key, lat, lon, group in suite["cases"]:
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
        self.assertGreaterEqual(len(suite["cases"]), 519)
