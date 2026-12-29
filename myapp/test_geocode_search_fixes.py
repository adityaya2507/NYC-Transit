"""Offline tests for local station fallback, brand+area ranking, Queens
hyphen variants and spelling tolerance. Providers are mocked throughout:
no network, no live geocoder calls."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from . import geocode, spelling

STATIONS = [
    {"id": "1", "name": "Astoria-Ditmars Blvd", "lat": 40.775, "lon": -73.912, "lines": ["N", "W"]},
    {"id": "2", "name": "Broadway Junction", "lat": 40.679, "lon": -73.905, "lines": ["A", "C", "J", "L", "Z"]},
    {"id": "3", "name": "Jackson Hts-Roosevelt Av", "lat": 40.746, "lon": -73.891, "lines": ["E", "F", "M", "R", "7"]},
    {"id": "4", "name": "23 St", "lat": 40.745, "lon": -73.993, "lines": ["1"]},
    {"id": "5", "name": "23 St", "lat": 40.744, "lon": -73.986, "lines": ["R", "W"]},
    {"id": "6", "name": "Fordham Rd", "lat": 40.862, "lon": -73.897, "lines": ["B", "D"]},
]


def place(name, lat, lon, category="place", kind="place", area="", label=""):
    return {"name": name, "label": label or area, "address": area, "area": area,
            "category": category, "kind": kind, "lat": lat, "lon": lon}


def run_api(query, answers, degraded=False):
    """answers: {lowercase search text: [places]}; missing text -> [].
    degraded=True marks Photon timed out in the report, as in the pilot."""
    def fake_search(text, full=False, near=None, report=None):
        if report is not None:
            report["geosearch"] = "ok"
            report["photon"] = "timeout" if degraded else "ok"
        return [dict(p) for p in answers.get(" ".join(text.lower().split()), [])]

    request = SimpleNamespace(method="GET", GET={"q": query}, META={})
    with patch.object(geocode, "search", fake_search), \
            patch.object(geocode, "_over_limit", lambda req: False), \
            patch.object(geocode, "_station_rows", lambda: list(STATIONS)):
        response = geocode.geocode_api(request)
    return response.status_code, json.loads(response.content)


def names(payload):
    return [r["name"] for r in payload.get("results", [])]


class LocalStationTests(unittest.TestCase):
    def test_station_intent_empty_providers(self):
        status, payload = run_api("Broadway Junction station", {}, degraded=True)
        self.assertEqual(status, 200)
        self.assertEqual(names(payload)[0], "Broadway Junction station")
        self.assertEqual(payload["results"][0]["category"], "station")
        self.assertEqual(payload["status"], "ok")
        self.assertIn("photon", payload["degraded"])

    def test_exact_station_name_without_station_word(self):
        _, payload = run_api("Broadway Junction", {})
        self.assertEqual(names(payload)[0], "Broadway Junction station")

    def test_abbreviated_catalog_name_long_form_query(self):
        _, payload = run_api("Jackson Heights Roosevelt Avenue station", {})
        self.assertEqual(names(payload)[0], "Jackson Hts-Roosevelt Av station")

    def test_partial_station_name(self):
        _, payload = run_api("Broadway Junc station", {})
        self.assertEqual(names(payload)[0], "Broadway Junction station")

    def test_same_name_stations_both_offered(self):
        _, payload = run_api("23 St station", {})
        self.assertEqual(names(payload)[:2], ["23 St station", "23 St station"])
        self.assertNotEqual(payload["results"][0]["station_id"],
                            payload["results"][1]["station_id"])

    def test_other_mode_not_answered_with_subway(self):
        for query in ("Fordham Metro-North station", "Murray Hill station LIRR",
                      "Eltingville station Staten Island Railway"):
            _, payload = run_api(query, {}, degraded=True)
            self.assertEqual(names(payload), [], query)

    def test_neighbourhood_search_not_hijacked(self):
        answers = {"astoria": [place("Astoria", 40.764, -73.923, "area", "neighbourhood")]}
        _, payload = run_api("Astoria", answers)
        self.assertEqual(names(payload), ["Astoria"])

    def test_degraded_neighbourhood_query_offers_stations_marked_degraded(self):
        # Codex integration finding (#250 review at 2c89433): with providers
        # down/empty, a neighbourhood query is answered by the local station
        # fallback. That is intentional, but it must stay visibly degraded
        # and the results must be stations, never a silent wrong-area pick
        # presented as the neighbourhood itself.
        status, payload = run_api("Astoria", {}, degraded=True)
        self.assertEqual(status, 200)
        self.assertEqual(payload["status"], "ok")
        self.assertIn("photon", payload["degraded"])
        self.assertEqual(names(payload), ["Astoria-Ditmars Blvd station"])
        self.assertEqual([r["category"] for r in payload["results"]], ["station"])

    def test_typo_station_via_correction(self):
        _, payload = run_api("Broadway Juntion station", {})
        self.assertEqual(names(payload)[0], "Broadway Junction station")


class BrandAreaTests(unittest.TestCase):
    PARK = place("Cobble Hill Park", 40.688, -73.996, "park", "park", "Cobble Hill, Brooklyn")
    TJ = place("Trader Joe's", 40.690, -73.993, "shop", "supermarket", "Cobble Hill, Brooklyn")

    def test_business_found_by_split_search_leads(self):
        answers = {"trader joe's cobble hill": [self.PARK], "cobble hill": [self.PARK],
                   "trader joe's": [self.TJ]}
        _, payload = run_api("Trader Joe's Cobble Hill", answers, degraded=True)
        self.assertEqual(names(payload)[0], "Trader Joe's")

    def test_park_alone_is_not_the_answer(self):
        answers = {"trader joe's cobble hill": [self.PARK], "cobble hill": [self.PARK]}
        _, payload = run_api("Trader Joe's Cobble Hill", answers, degraded=True)
        self.assertNotIn("Cobble Hill Park", names(payload))
        self.assertEqual(payload["status"], "no_match_partial")

    def test_exact_park_query_unchanged(self):
        answers = {"cobble hill park": [self.PARK]}
        _, payload = run_api("Cobble Hill Park", answers)
        self.assertEqual(names(payload), ["Cobble Hill Park"])

    def test_generic_missing_word_keeps_area(self):
        central = place("Central Park", 40.782, -73.965, "park", "park")
        _, payload = run_api("Central Park Zoo", {"central park zoo": [central]})
        self.assertEqual(names(payload), ["Central Park"])

    def test_borough_scale_business(self):
        tj_si = place("Trader Joe's", 40.565, -74.166, "shop", "supermarket", "Staten Island")
        lighthouse = place("Staten Island Lighthouse", 40.576, -74.141, "place", "place")
        si = place("Staten Island", 40.579, -74.150, "area", "borough")
        answers = {"trader joe's staten island": [lighthouse], "staten island": [si],
                   "trader joe's": [tj_si]}
        _, payload = run_api("Trader Joe's Staten Island", answers, degraded=True)
        self.assertEqual(names(payload)[0], "Trader Joe's")


class QueensHyphenTests(unittest.TestCase):
    def test_variants(self):
        for typed in ("37 10 Ditmars Blvd", "37\u201310 Ditmars Blvd",
                      "37 - 10 Ditmars Blvd", "3710 Ditmars Blvd"):
            self.assertEqual(geocode.queens_hyphen_variant(typed),
                             "37-10 Ditmars Blvd", typed)

    def test_not_queens(self):
        for typed in ("37-10 Ditmars Blvd", "350 5th Ave", "12 34 Street", "Ditmars Blvd"):
            self.assertIsNone(geocode.queens_hyphen_variant(typed), typed)

    def test_variant_searched(self):
        address = place("37-10 Ditmars Blvd", 40.775, -73.917, "address", "address")
        _, payload = run_api("37 10 Ditmars Blvd", {"37-10 ditmars blvd": [address]})
        self.assertEqual(names(payload)[0], "37-10 Ditmars Blvd")

    def test_real_house_number_wins(self):
        typed = place("3710 Broadway", 40.829, -73.947, "address", "address")
        queens = place("37-10 Broadway", 40.760, -73.920, "address", "address")
        answers = {"3710 broadway": [typed], "37-10 broadway": [queens]}
        _, payload = run_api("3710 Broadway", answers)
        self.assertEqual(names(payload)[0], "3710 Broadway")


class SpellingTests(unittest.TestCase):
    def test_new_vocabulary(self):
        self.assertEqual(spelling.correct("Weeksvile Heritage Center"),
                         "Weeksville Heritage Center")
        self.assertEqual(spelling.correct("Broadway Juntion"), "Broadway Junction")

    def test_hyphenated_parts(self):
        self.assertEqual(spelling.correct("Astoria-Ditmars"), None)  # already known
        self.assertEqual(spelling.correct("Metro-Nroth"), "Metro-North")


if __name__ == "__main__":
    unittest.main()
