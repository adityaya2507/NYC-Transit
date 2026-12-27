"""QA3-02: does a trip from a station consider walking to the different station next door and starting there?

    python docs/qa3-comparison/next_door.py      (from the repository root; offline)

For every pair of separate stations at most MAX_WALK_MIN apart on the street, plan from one to a stop four along each
line of the other, and compare with the independent reference in compare.py. Both ways round."""
import sys
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent))
from compare import NY, Reference, planner, timetable, tr  # noqa: E402

MAX_WALK_MIN, STOPS_ALONG, SLOWER_MIN = 6, 4, 5
WHEN = datetime(2017, 7, 12, 13, 0, tzinfo=NY)


def main():
    table = timetable.Timetable(timetable._read(Path("myapp/testdata/timetable_2017.json.gz")))
    ref, subway = Reference(table), {s["id"] for s in tr.catalog()["stations"]}
    midnight, seen, slow, total = timetable.midnight_epoch(WHEN.date()), set(), [], 0
    for a, links in sorted(tr._graph()[2].items(), key=lambda x: str(x[0])):
        for b, minutes, inside in links:
            if a not in subway or b not in subway or inside or minutes > MAX_WALK_MIN or b in tr._siblings(a):
                continue
            goals = set()
            for p in table.patterns:
                if b in p["stops"][:-1]:
                    goals.add(p["stops"][min(p["stops"].index(b) + STOPS_ALONG, len(p["stops"]) - 1)])
            for goal in sorted(goals, key=str):
                for x, y in ((a, goal), (goal, a)):
                    if y in tr._siblings(x) or (x, y) in seen:
                        continue
                    seen.add((x, y))
                    with patch("myapp.timetable.current", return_value=table), patch.object(timetable, "downloads_allowed", return_value=False):
                        options = (planner.plan_timed(start=x, goal=y, depart=WHEN, live=False, table=table, avoid=("bus",)) or {}).get("options", [])
                    found = ref.earliest(x, y, WHEN)
                    if not options or not found:
                        continue
                    total += 1
                    best = min(options, key=lambda o: o["arrive_at"])
                    late = (best["arrive_at"] - midnight - found[0]) / 60
                    fares = min(o["fare"]["total"] for o in options)
                    if late > SLOWER_MIN:
                        one_ride = len(found[1]) == 1
                        slow.append((round(late, 1), "from" if x == a else "to", f"{tr.station_name(x)} [{x}]", f"{tr.station_name(y)} [{y}]",
                                     [l["route"] for l in best["legs"] if l["kind"] == "ride"], fares, found[1], one_ride))
    return total, sorted(slow, key=lambda r: -r[0])


if __name__ == "__main__":
    total, slow = main()
    dear = [r for r in slow if r[7] and r[5] > 3]
    print(f"{total} trips; more than {SLOWER_MIN} min slower than possible: {len(slow)} (starting next door {sum(r[1] == 'from' for r in slow)}, ending next door {sum(r[1] == 'to' for r in slow)})")
    print(f"of those, one direct ride exists for one fare but every option shown costs more: {len(dear)}")
    for r in slow[:int(sys.argv[1]) if len(sys.argv) > 1 else 12]:
        print("  ", r[:7])
