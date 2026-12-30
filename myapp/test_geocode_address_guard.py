"""QA3-19: on top of #250: a house address is never answered with a subway station, and a four-digit house number
costs a second lookup only when the first finds nothing good. The hyphen retry runs in full search too
(Codex integration correction on #250, 8223548960), and its provider failures use #228's PROVIDER_ERRORS."""
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from myapp import geocode


def address(name, lat=40.68, lon=-73.97):
    return {"name": name, "label": "", "address": "", "area": "", "category": "address", "kind": "address", "lat": lat, "lon": lon}


class AddressGuardTests(SimpleTestCase):
    def ask(self, query, world=None, full=False):
        """The API's answer and the texts it looked up. `world`: {text: places}; None = every service is down.
        A world value that is an exception is raised for that text instead of returned."""
        cache.clear()
        asked = []

        def search(text, full=False, near=None, report=None):
            asked.append(text)
            if world is None:
                raise OSError("down")
            found = world.get(text, [])
            if isinstance(found, BaseException):
                raise found
            return [dict(p) for p in found]

        params = {"q": query, "full": "1"} if full else {"q": query}
        with patch.object(geocode, "search", search):
            return self.client.get("/api/geocode/", params), asked

    def test_a_house_address_is_never_a_station(self):
        for query in ("620 Atlantic Avenue", "450 Clarkson Avenue", "63-108 Woodhaven Boulevard"):
            for world in (None, {}):
                for full in (False, True):
                    with self.subTest(query, services="down" if world is None else "up, nothing found", full=full):
                        answer, _ = self.ask(query, world, full=full)
                        self.assertEqual(answer.json()["results"], [])
                        self.assertEqual(answer.status_code, 503 if world is None else 200)

    def test_numbered_stations_still_answer_when_services_are_down(self):
        for query, station in (("14 St Union Sq", "14 St-Union Sq"), ("161 Yankee Stadium", "161 St-Yankee Stadium"),
                               ("Union Sq 14 St", "14 St-Union Sq"), ("Broadway Junction", "Broadway Junction")):
            with self.subTest(query):
                self.assertTrue(self.ask(query)[0].json()["results"][0]["name"].startswith(station))

    def test_a_four_digit_house_number_is_looked_up_once_when_found(self):
        for full in (False, True):
            with self.subTest(full=full):
                answer, asked = self.ask("1501 Broadway", {"1501 Broadway": [address("1501 Broadway")]}, full=full)
                self.assertEqual(asked, ["1501 Broadway"])
                self.assertEqual([p["name"] for p in answer.json()["results"]], ["1501 Broadway"])

    def test_a_queens_address_without_its_hyphen_is_still_found(self):
        # Both spellings, in quick and in full search: the provider only knows
        # "37-10 Ditmars Blvd", so the hyphen form must be retried either way.
        for query in ("3710 Ditmars Blvd", "37 10 Ditmars Blvd"):
            for full in (False, True):
                with self.subTest(query, full=full):
                    answer, asked = self.ask(query, {"37-10 Ditmars Blvd": [address("37-10 Ditmars Boulevard")]}, full=full)
                    self.assertEqual(asked, [query, "37-10 Ditmars Blvd"])
                    self.assertEqual(answer.json()["results"][0]["name"], "37-10 Ditmars Boulevard")
                    self.assertEqual(answer.json()["corrected"], "37-10 Ditmars Blvd")

    def test_a_failed_hyphen_retry_is_not_a_500(self):
        # #228: a malformed provider payload (TypeError/KeyError/...) is that
        # provider's failure, never a 500 -- including on the hyphen retry.
        for full in (False, True):
            with self.subTest(full=full):
                world = {"37-10 Ditmars Blvd": TypeError("malformed payload")}
                answer, asked = self.ask("3710 Ditmars Blvd", world, full=full)
                # Quick search then tries the split reading ("Ditmars Blvd" as
                # the place); full search does not split.
                self.assertEqual(asked, ["3710 Ditmars Blvd", "37-10 Ditmars Blvd"] +
                                 ([] if full else ["Ditmars Blvd"]))
                self.assertEqual(answer.status_code, 200)
                self.assertEqual(answer.json()["results"], [])

    def test_queens_address_during_an_outage_is_a_503_not_a_station(self):
        # No hyphen retry into a known outage. Quick search still tries its
        # split readings (place part only, pre-existing #250 behaviour);
        # full search asks exactly once.
        split_lookups = {"3710 Ditmars Blvd": ["Ditmars Blvd"],
                         "37 10 Ditmars Blvd": ["10 Ditmars Blvd", "Ditmars Blvd"],
                         "37-10 Ditmars Blvd": ["Ditmars Blvd"]}
        for query, split in split_lookups.items():
            for full in (False, True):
                with self.subTest(query, full=full):
                    answer, asked = self.ask(query, None, full=full)
                    self.assertEqual(answer.status_code, 503)
                    self.assertEqual(answer.json()["results"], [])
                    self.assertEqual(asked, [query] + ([] if full else split))
