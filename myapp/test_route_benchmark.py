"""Guard the optional-predicate shortcut on a small transfer graph."""
from django.test import SimpleTestCase

from . import router


class OptionalFilterTests(SimpleTestCase):
    def test_no_filters_match_explicit_allow_and_respect_restrictions(self):
        routes = [
            router.Route("A", "N", ["start", "exit"], [0, 60], [100]),
            router.Route("B", "N", ["entry", "goal"], [0, 60], [600]),
        ]
        serving = router.index_routes(routes)
        walks = {"exit": [("entry", 1, True)]}

        def plan(**kwargs):
            return router.raptor(routes, serving, walks, [("start", 0)], {"goal": 0},
                                 0, router.Options(**kwargs))

        result = plan()
        self.assertTrue(result)
        self.assertEqual(result, plan(allowed=lambda _: True, boardable=lambda _: True))
        self.assertEqual(result[0]["arrive"], 660)
        self.assertEqual(plan(allowed=lambda name: name != "B"), [])
        for blocked in ("entry", "exit", "goal"):
            with self.subTest(blocked=blocked):
                self.assertEqual(plan(boardable=lambda stop: stop != blocked), [])
