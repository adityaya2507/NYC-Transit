"""CL-92: CL-72's route-quality check at night.

    python docs/cl92-overnight/check.py [out.csv]      (from the root of the tree to check; offline, about a minute)

Runs `docs/cl72-route-quality/check.py` unchanged (same findings, same independent connection scan, same thresholds)
with only its leave-at times and seeds replaced: four night times on the 2017 test timetable, when the subway runs
its overnight pattern (locals on the express tracks, the A to Rockaway Park shuttle, no B, C, W or Z) and the Staten
Island Ferry runs hourly. Buses are left out, as in CL-72.

The CL-72 script is read from this file's own checkout (docs/cl72-route-quality next to this folder), and the app
code from the current directory, so the same check can be run against another tree:

    cd /path/to/other/tree && python /path/to/this/docs/cl92-overnight/check.py out.csv
"""
import importlib.util
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

CL72 = Path(__file__).resolve().parent.parent / "cl72-route-quality" / "check.py"
AUDIT_SEED, HOLDOUT_SEED = 20261231, 20261232
spec = importlib.util.spec_from_file_location("cl72_check", CL72)
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)  # sets Django up from the current directory
NY = check.NY
NIGHT_TIMES = [
    ("Wed 01:30", datetime(2017, 7, 12, 1, 30, tzinfo=NY)),  # Tuesday night
    ("Thu 03:30", datetime(2017, 7, 13, 3, 30, tzinfo=NY)),  # Wednesday night, the quietest hour
    ("Sat 02:15", datetime(2017, 7, 15, 2, 15, tzinfo=NY)),  # Friday night
    ("Sun 04:40", datetime(2017, 7, 16, 4, 40, tzinfo=NY)),  # Saturday night, before the Sunday pattern starts
]
check.TIMES = NIGHT_TIMES
check.AUDIT_SEED, check.HOLDOUT_SEED = AUDIT_SEED, HOLDOUT_SEED


def summary(rows):
    for cohort in ("audit", "holdout"):
        mine = [r for r in rows if r["cohort"] == cohort]
        shown = {(r["pair"], r["when"], r["start"], r["goal"], r["option"]) for r in mine if r["option"] != "-"}
        journeys = {(r["pair"], r["when"], r["start"], r["goal"]) for r in mine}
        counts = defaultdict(set)
        for r in mine:
            key = (r["pair"], r["when"], r["start"], r["goal"], r["option"])
            counts[r["finding"] + (" (next door)" if r["next_door"] else "")].add(key)
        print(f"{cohort}: {len(journeys)} journeys, {len(shown)} options shown; "
              + ", ".join(f"{k} {len(v)}" for k, v in sorted(counts.items())))


if __name__ == "__main__":
    summary(check.main(sys.argv[1] if len(sys.argv) > 1 else "overnight.csv"))
