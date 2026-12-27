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
        answers = {"Times Square": ({"point": TIMES_SQ, "text": "Times Square"}, 10.0),
                   "Empire State Building": ({"point": (40.80, -73.96), "text": "Empire"}, 20.0)}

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
        for name, (_kind, _base, gap) in bench.PUBLIC.items():
            self.assertGreaterEqual(gap, 1.0, f"{name}: public servers get at most one request a second")

    def test_render_has_both_tables(self):
        text = bench.render({"a": {"hits": 1, "n": 2, "errors": 0, "p50": 12.4, "p95": 70.0, "by_kind": {"park": [1, 2]}}}, 2)
        self.assertIn("| a | 1/2 (50%) | 12 | 70 | 0 |", text)
        self.assertIn("| park | 1/2 |", text)
        empty = bench.render({"b": {"hits": 0, "n": 0, "errors": 0, "p50": None, "p95": None, "by_kind": {}}}, 0)
        self.assertIn("| b | 0/0 | — | — | 0 |", empty)


class ParsingTests(SimpleTestCase):
    def test_nominatim_answer(self):
        payload = [{"lat": "40.758", "lon": "-73.9855", "display_name": "Times Square, Manhattan"}]
        with mock.patch("urllib.request.urlopen", return_value=reply(payload)) as urlopen:
            result, ms = bench.ask("nominatim", "http://n", "Times Square")
        self.assertEqual(result, {"point": (40.758, -73.9855), "text": "Times Square, Manhattan"})
        request = urlopen.call_args[0][0]
        self.assertIn("bounded=1", request.full_url)
        self.assertIn("nyc-transit-class-project", request.get_header("User-agent"))
        self.assertGreaterEqual(ms, 0)

    def test_each_server_gets_the_bounds_in_its_own_order(self):
        from urllib.parse import parse_qs, urlsplit

        with mock.patch("urllib.request.urlopen", return_value=reply([])) as urlopen:
            bench.ask("nominatim", "http://n", "Times Square")
        q = parse_qs(urlsplit(urlopen.call_args[0][0].full_url).query)
        left, top, right, bottom = map(float, q["viewbox"][0].split(","))
        self.assertEqual((left, top, right, bottom), (-74.27, 40.93, -73.68, 40.48))
        self.assertEqual(q["bounded"], ["1"])
        with mock.patch("urllib.request.urlopen", return_value=reply({"features": []})) as urlopen:
            bench.ask("photon", "http://p", "Times Square")
        q = parse_qs(urlsplit(urlopen.call_args[0][0].full_url).query)
        min_lon, min_lat, max_lon, max_lat = map(float, q["bbox"][0].split(","))
        self.assertLess(min_lat, max_lat, "Photon reads bbox as min lon, min lat, max lon, max lat")
        self.assertLess(min_lon, max_lon)
        self.assertEqual((min_lon, min_lat, max_lon, max_lat), (-74.27, 40.48, -73.68, 40.93))

    def test_bounds_match_the_app(self):
        from myapp import geocode

        self.assertEqual(tuple(float(v) for v in bench.PHOTON_BBOX.split(",")), tuple(geocode.NYC_BBOX))

    def test_photon_answer_is_lon_lat(self):
        payload = {"features": [{"geometry": {"coordinates": [-73.9855, 40.758]}, "properties": {"name": "Times Square"}}]}
        with mock.patch("urllib.request.urlopen", return_value=reply(payload)):
            result = bench.ask("photon", "http://p", "Times Square")[0]
        self.assertEqual(result["point"], (40.758, -73.9855))
        self.assertIn("Times Square", result["text"])

    def test_nothing_found(self):
        with mock.patch("urllib.request.urlopen", return_value=reply([])):
            self.assertIsNone(bench.ask("nominatim", "http://n", "zzz")[0])
        with mock.patch("urllib.request.urlopen", return_value=reply({"features": []})):
            self.assertIsNone(bench.ask("photon", "http://p", "zzz")[0])

    def test_public_servers_are_only_asked_when_requested(self):
        with mock.patch.object(bench, "run", return_value={}) as run, mock.patch("sys.stdout", new=io.StringIO()):
            bench.main([], env={})
        self.assertEqual(set(run.call_args[0][0]), set(bench.SELF_HOSTED))
        with mock.patch.object(bench, "run", return_value={}) as run, mock.patch("sys.stdout", new=io.StringIO()):
            bench.main([], env={"PUBLIC_ENGINES": "1"})
        self.assertEqual(set(run.call_args[0][0]), set(bench.ENGINES))
        with mock.patch.object(bench, "run", return_value={}) as run, mock.patch("sys.stdout", new=io.StringIO()):
            bench.main(["photon"], env={"PUBLIC_ENGINES": "1"})
        self.assertEqual(set(run.call_args[0][0]), {"photon (self-hosted)", "photon (public)"})

    def test_cases_file_matches_the_schema_the_script_reads(self):
        cases = bench.CASES["cases"]
        self.assertTrue(cases)
        for case in cases:
            self.assertIn(len(case), (5, 6), case)
            query, key, lat, lon, group = case[:5]
            self.assertTrue(query and group, case)
            self.assertEqual(lat is None, lon is None, case)
            if group == "negative":
                self.assertEqual((key, lat), ("", None), case)


class CaseScoringTests(SimpleTestCase):
    def hit(self, point, text=""):
        return {"point": point, "text": text}

    def test_point_case_uses_its_own_radius_when_given(self):
        near = self.hit((40.7580, -73.9700))  # about 1.3 km east of Times Sq
        self.assertTrue(bench.is_right(["Times Square", "Times", *TIMES_SQ, "landmark"], near))  # default 1.5 km
        self.assertFalse(bench.is_right(["Times Square", "Times", *TIMES_SQ, "landmark", 0.5], near))
        self.assertFalse(bench.is_right(["Times Square", "Times", *TIMES_SQ, "landmark"], None))

    def test_chain_case_matches_any_branch_by_name(self):
        case = ["Joe's Pizza", "Joe's Pizza", None, None, "restaurant"]
        self.assertTrue(bench.is_right(case, self.hit((40.73, -74.00), "Joe's Pizza, Carmine Street")))
        self.assertFalse(bench.is_right(case, self.hit((40.73, -74.00), "Joe's Bar")))
        self.assertFalse(bench.is_right(case, None))

    def test_negative_case_is_right_when_nothing_in_nyc_comes_back(self):
        case = ["Eiffel Tower Paris", "", None, None, "negative"]
        self.assertTrue(bench.is_right(case, None))
        self.assertTrue(bench.is_right(case, self.hit((48.858, 2.294), "Tour Eiffel")))
        self.assertFalse(bench.is_right(case, self.hit((40.75, -73.98), "Eiffel Tower replica")))
