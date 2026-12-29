"""Spelling help for place search: "Fort Tyron" -> "Fort Tryon", "Brooklyn Brige" -> "Brooklyn Bridge".

The address services match words exactly, so a typo finds nothing. When a search comes back
empty we correct each unknown word to the closest NYC word we know (one or two letters off,
swaps counted as one) and search again, then say "Showing results for …".

The words come from the subway station names, the street names in the MTA entrance data, and
a list of landmark, park, campus and neighbourhood words below. Nothing here is a coordinate:
the corrected text is still looked up by the address services.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from .stations import catalog

EXITS_PATH = Path(__file__).with_name("data") / "exits.json"
MIN_WORD = 4  # shorter words are too easy to "correct" into something else
LANDMARK_WORDS = """
academy airport american apollo aquarium arena armory art arthur astoria atlantic avenue barclays
baruch battery bay beach bedford bensonhurst bethesda bowling bridge bronx brooklyn brookfield
bryant building bushwick canal carnegie carroll castle cathedral center central chelsea chinatown
chrysler citi city clinton cloisters cobble college columbia coney corona cortelyou crown cunningham
divine dumbo dyker ellis empire exchange fashion field flatbush flatiron flushing fordham forest
fort fulton gantry garden gardens governors gowanus gracie gramercy grand greene greenpoint
greenwich guggenheim hall harbor harlem heights high highbridge hook hospital hudson hunter
inwood island jackson jacob javits juilliard kennedy kings kissena lafayette laguardia lenox library
liberty lincoln line macys madison manhattan marine market meadows memorial metropolitan midtown
modern morningside mount museum natural new newtown oculus park parkway pelham penn piers plaza
port pratt prospect queens radio randalls red riverbank riverside rockaway rockefeller roosevelt
sinai square stadium staten station stock stuyvesant sunset tandon terminal theater tompkins
junction heights boulevard wholesale supermarket pharmacy roastery heritage
weeksville eltingville moynihan maimonides ditmars north south east west metro
tower trade tryon union university upper urban van village wagner wall wards washington
williamsburg wollman world yankee yards york zoo
""".split()


def _words(text):
    return {w for w in re.findall(r"[a-z]+", (text or "").lower()) if len(w) >= MIN_WORD}


@lru_cache(maxsize=1)
def vocabulary():
    words = set(LANDMARK_WORDS)
    for station in catalog().get("stations", []):
        words |= _words(station.get("name"))
    try:
        exits = json.loads(EXITS_PATH.read_text())["exits"]
        for listed in exits.values():
            for e in listed:
                words |= _words(e.get("streets"))
    except (OSError, ValueError, KeyError):
        pass
    return frozenset(words)


def distance(a, b, limit=2):
    """Damerau-Levenshtein (adjacent swaps count once), giving up past `limit`."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev2, prev = None, list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        row = [i] + [0] * len(b)
        for j, cb in enumerate(b, 1):
            row[j] = min(prev[j] + 1, row[j - 1] + 1, prev[j - 1] + (ca != cb))
            if i > 1 and j > 1 and ca == b[j - 2] and a[i - 2] == cb:
                row[j] = min(row[j], prev2[j - 2] + 1)
        if min(row) > limit:
            return limit + 1
        prev2, prev = prev, row
    return prev[-1]


def correct_word(word, vocab=None):
    vocab = vocab or vocabulary()
    w = word.lower()
    if len(w) < MIN_WORD or w in vocab or not w.isalpha():
        return None
    limit = 1 if len(w) <= 6 else 2
    best, best_d = None, limit + 1
    landmarks = set(LANDMARK_WORDS)
    for v in vocab:
        if abs(len(v) - len(w)) > limit:
            continue
        d = distance(w, v, limit)
        # prefer: closer, then same first letter, then landmark words, then alphabetical (stable)
        key = (d, v[0] != w[0], v not in landmarks, v)
        if d <= limit and (best is None or key < best_key):
            best, best_d, best_key = v, d, key
    return best if best_d <= limit else None


def correct(query):
    """The query with unknown words corrected, or None when nothing changed."""
    changed = False
    out = []
    for token in re.split(r"(\s+)", query):
        if token.strip() and "-" in token and not token[:1].isdigit():
            # "Metro-North", "Astoria-Ditmars": correct each part, keep the hyphen.
            parts = []
            for part in token.split("-"):
                fix = correct_word(part)
                if fix:
                    changed = True
                    part = fix.capitalize() if part[:1].isupper() else fix
                parts.append(part)
            token = "-".join(parts)
        else:
            fix = correct_word(token) if token.strip() else None
            if fix:
                changed = True
                token = fix.capitalize() if token[:1].isupper() else fix
        out.append(token)
    return "".join(out) if changed else None
