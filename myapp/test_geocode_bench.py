"""IN-13: the geocoder benchmark script (scripts/geocode_bench.py) scores and parses correctly, offline."""
import importlib.util
import io
import json
from pathlib import Path
from unittest import mock

from django.test import SimpleTestCase

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "geocode_bench.py"
spec = importlib.util.spec_from_file_location("geocode_bench", SCRIPT)
bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bench)

TIMES_SQ = (40.7580, -73.9855)
CASES = [
    ["Times Square", "Times", *TIMES_SQ, "attraction"],
    ["Empire State Building", "Empire", 40.7484, -73.9857, "attraction"],
    ["10001", "100", 40.7506, -73.9972, "postal"],
]


def reply(payload):
    response = mock.MagicMock()
    response.__enter__.return_value.read.return_value = json.dumps(payload).encode()
    return response


class ScoringTests(SimpleTestCase):
    def test_distance(self):
        self.assertAlmostEqual(bench.km(TIMES_SQ, (40.7484, -73.9857)), 1.07, places=2)
        self.assertEqual(bench.km(TIMES_SQ, TIMES_SQ), 0)

    def test_percentile_is_nearest_rank(self):
        self.assertEqual(bench.percentile([5], 0.95), 5)
        self.assertEqual(bench.percentile(list(range(1, 21)), 0.95), 19)
        self.assertEqual(bench.percentile(list(range(1, 101)), 0.5), 50)

    def test_hits_misses_and_errors(self):
        answers = {"Times Square": (TIMES_SQ, 10.0), "Empire State Building": ((40.80, -73.96), 20.0)}

        def ask(kind, base, query):
            if query not in answers:
                raise OSError("timeout")
            return answers[query]

        results = bench.run({"fake": ("nominatim", "http://x", 0)}, CASES, ask=ask, sleep=lambda s: None)["fake"]
        self.assertEqual((results["hits"], results["n"], results["errors"]), (1, 3, 1))
        self.assertEqual(results["by_kind"], {"attraction": [1, 2], "postal": [0, 1]})
        self.assertEqual(results["p50"], 15.0)

    def test_public_servers_are_paced(self):
        pauses = []
        bench.run({"public": ("nominatim", "http://x", 1.1)}, CASES, ask=lambda *a: (None, 1.0), sleep=pauses.append)
        self.assertEqual(pauses, [1.1, 1.1, 1.1], "Nominatim's usage policy: at most one request a second")
        self.assertGreaterEqual(bench.ENGINES["nominatim (public)"][2], 1.0)

    def test_render_has_both_tables(self):
        text = bench.render({"a": {"hits": 1, "n": 2, "errors": 0, "p50": 12.4, "p95": 70.0, "by_kind": {"park": [1, 2]}}}, 2)
        self.assertIn("| a | 1/2 (50%) | 12 | 70 | 0 |", text)
        self.assertIn("| park | 1/2 |", text)
        empty = bench.render({"b": {"hits": 0, "n": 0, "errors": 0, "p50": None, "p95": None, "by_kind": {}}}, 0)
        self.assertIn("| b | 0/0 | — | — | 0 |", empty)


class ParsingTests(SimpleTestCase):
    def test_nominatim_answer(self):
        with mock.patch("urllib.request.urlopen", return_value=reply([{"lat": "40.758", "lon": "-73.9855"}])) as urlopen:
            point, ms = bench.ask("nominatim", "http://n", "Times Square")
        self.assertEqual(point, (40.758, -73.9855))
        request = urlopen.call_args[0][0]
        self.assertIn("bounded=1", request.full_url)
        self.assertIn("nyc-transit-class-project", request.get_header("User-agent"))
        self.assertGreaterEqual(ms, 0)

    def test_photon_answer_is_lon_lat(self):
        payload = {"features": [{"geometry": {"coordinates": [-73.9855, 40.758]}}]}
        with mock.patch("urllib.request.urlopen", return_value=reply(payload)):
            self.assertEqual(bench.ask("photon", "http://p", "Times Square")[0], (40.758, -73.9855))

    def test_nothing_found(self):
        with mock.patch("urllib.request.urlopen", return_value=reply([])):
            self.assertIsNone(bench.ask("nominatim", "http://n", "zzz")[0])
        with mock.patch("urllib.request.urlopen", return_value=reply({"features": []})):
            self.assertIsNone(bench.ask("photon", "http://p", "zzz")[0])

    def test_main_filters_engines_and_never_reaches_the_network(self):
        with mock.patch.object(bench, "run", return_value={}) as run, mock.patch("sys.stdout", new=io.StringIO()):
            bench.main(["self-hosted"])
        self.assertEqual(set(run.call_args[0][0]), {"nominatim (self-hosted)", "photon (self-hosted)"})

    def test_cases_file_is_the_search_suite(self):
        self.assertEqual(len(bench.CASES["cases"]), 157)
        self.assertTrue(all(len(c) == 5 for c in bench.CASES["cases"]))
