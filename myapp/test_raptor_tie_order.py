"""BUG-104: the same request gets the same trip, whatever Python's hash seed.

RAPTOR keeps the stations reached in a round as sets of station ids. A set of strings is iterated in an order
that changes with the hash seed, which differs between processes (each gunicorn worker, every restart). Every
comparison in the search is a strict `<`, so of two equally quick ways to a station the first one looked at
wins. Before the fix, journey-matrix case 1247 (St George -> 28 St, Sunday 22:43) offered 3 options under
some seeds and 2 under others (Account 1, on #283).

Each case runs the search in fresh interpreters under several hash seeds and needs one answer from all of them.
"""
import os
import subprocess
import sys

from django.test import SimpleTestCase

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEEDS = range(12)  # with two tied stations, 12 seeds all agreeing by chance is 1 in 2,048

# Two lines from S reach P and Q at the same moment. Round 2 then scans the line from P and the line from Q,
# and both reach G at the same moment: which one the trip uses depended on the order of {"P", "Q"}.
TIED_RIDES = """
from myapp import router
H = 3600
routes = [router.Route("A", "N", ["S", "P"], [0, 600], [7 * H]),
          router.Route("B", "N", ["S", "Q"], [0, 600], [7 * H]),
          router.Route("C", "N", ["P", "G"], [0, 600], [7 * H + 900]),
          router.Route("D", "N", ["Q", "G"], [0, 600], [7 * H + 900])]
journeys = router.raptor(routes, router.index_routes(routes), {}, [("S", 0)], {"G": 0}, 7 * H)
print([[p[1].route for p in j["parts"] if p[0] == "ride"] for j in journeys])
"""

# Two lines from S reach P and Q at the same moment, and each has the same 5-minute passage to G:
# which ride the trip uses depended on the order the walks were taken in.
TIED_WALKS = """
from myapp import router
H = 3600
routes = [router.Route("A", "N", ["S", "P"], [0, 600], [7 * H]),
          router.Route("B", "N", ["S", "Q"], [0, 600], [7 * H])]
walks = {"P": [("G", 5, True)], "Q": [("G", 5, True)]}
journeys = router.raptor(routes, router.index_routes(routes), walks, [("S", 0)], {"G": 0}, 7 * H)
print([[p[1].route for p in j["parts"] if p[0] == "ride"] for j in journeys])
"""


def _answers(code):
    answers = set()
    for seed in SEEDS:
        env = dict(os.environ, PYTHONHASHSEED=str(seed))
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True)
        answers.add(out.stdout.strip())
    return answers


class RaptorTieOrder(SimpleTestCase):
    def test_tied_rides_give_one_answer_under_every_hash_seed(self):
        answers = _answers(TIED_RIDES)
        self.assertEqual(len(answers), 1, answers)
        self.assertIn(answers.pop(), ("[['A', 'C']]", "[['B', 'D']]"))  # a two-ride trip either way

    def test_tied_walks_give_one_answer_under_every_hash_seed(self):
        answers = _answers(TIED_WALKS)
        self.assertEqual(len(answers), 1, answers)
        self.assertIn(answers.pop(), ("[['A']]", "[['B']]"))
