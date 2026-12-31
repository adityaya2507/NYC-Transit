"""Build bus_bug112.json.gz: the slice of the bundled bus timetable that BUG-112's journeys use (CL-95).

Amsterdam Av/W 161 St (404853) -> Yellowstone Blvd/65 Av (552935), and CL-93's three fare controls that Codex
asked CL-95 to keep (#320): W 66 St/Amsterdam Av (403513) -> Jamaica Av/170 St (503406), Bedford Av/Lafayette Av
(303417) -> Boston Rd/E 165 St (103985), Unionport Rd/Metropolitan Av (103936) -> Batchelder St/Avenue Z (350074).
The planner only takes bus patterns that
stop near a trip's start or end (planner._bus_extras), so the slice keeps every pattern with a stop within
KEEP_METRES of either end, every stop near the ends, and every stop near a kept pattern's stops (the bus-to-bus
and bus-to-subway walks). Each pattern keeps only the trips of services that run on DAYS (the journeys' days,
plus the day before and after for late and early trips). The services themselves stay whole, so the slice covers the same dates as its source. With it, the
journey tests no longer depend on the bundled schedule still covering 19 Dec 2026 (Codex on #320).

Run from the repo root: python myapp/testdata/build_bus_bug112.py [source bus.json.gz]
"""
import gzip
import json
import math
import sys
from array import array
from base64 import b64decode, b64encode
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent
SOURCE = HERE.parent / "data" / "bus.json.gz"
TARGET = HERE / "bus_bug112.json.gz"
ENDS = ("404853", "552935", "403513", "503406", "303417", "103985", "103936", "350074")
KEEP_METRES = 1000  # beyond planner.END_STOPS_METRES (900): every pattern the search can pick at either end
NEAR_PATTERN_METRES = 450  # beyond buses.TO_SUBWAY_METRES (400) and BUS_TO_BUS_METRES (200)
DAYS = ("20261215", "20261216", "20261217", "20261218", "20261219", "20261220")  # the journeys' days and their neighbours


def unpack(text):
    out = array("i")
    out.frombytes(b64decode(text))
    return list(out)


def pack(numbers):
    return b64encode(array("i", numbers).tobytes()).decode("ascii")


def metres(a, b):
    dlat = math.radians(b[0] - a[0])
    dlon = math.radians(b[1] - a[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6371000 * math.hypot(dlat, dlon)


def build(source=SOURCE, target=TARGET):
    with gzip.open(source, "rt", encoding="utf-8") as f:
        table = json.load(f)
    if table.get("format") != 2:
        raise SystemExit("expected a format-2 (packed) bus table")
    ids, stops = table["stop_ids"], table["stops"]
    where = {sid: (v[1], v[2]) for sid, v in stops.items()}
    near_end = {sid for sid, p in where.items() if any(metres(p, where[e]) <= KEEP_METRES for e in ENDS)}
    kept = [p for p in table["patterns"] if any(ids[i] in near_end for i in unpack(p["stops"]))]
    on_patterns = {ids[i] for p in kept for i in unpack(p["stops"])}
    keep = set(near_end) | on_patterns
    cells = {}
    for sid in on_patterns:
        cells.setdefault((round(where[sid][0], 2), round(where[sid][1], 2)), []).append(where[sid])
    for sid, p in where.items():
        if sid in keep:
            continue
        cell = (round(p[0], 2), round(p[1], 2))
        for di in (-0.01, 0, 0.01):
            for dj in (-0.01, 0, 0.01):
                near = cells.get((round(cell[0] + di, 2), round(cell[1] + dj, 2)), ())
                if any(metres(p, q) <= NEAR_PATTERN_METRES for q in near):
                    keep.add(sid)
    new_ids = [sid for sid in ids if sid in keep] + sorted(keep - set(ids))
    index = {sid: i for i, sid in enumerate(new_ids)}
    def runs(s):
        weekdays = {datetime.strptime(d, "%Y%m%d").weekday(): d for d in DAYS}
        return any(d in s["add"] or (d not in s["remove"] and s["days"][w] == "1" and s["start"] <= d <= s["end"])
                   for w, d in weekdays.items())
    running = {sid for sid, s in table["services"].items() if runs(s)}
    patterns = []
    for p in kept:
        q = dict(p)
        q["stops"] = pack([index[ids[i]] for i in unpack(p["stops"])])
        q["trips"] = {sid: v for sid, v in p["trips"].items() if sid in running}
        if q["trips"]:  # a pattern with no trip on these days is never picked (planner._bus_extras' running())
            patterns.append(q)
    routes = {p["route"] for p in patterns}
    out = dict(table, stop_ids=new_ids, stops={sid: stops[sid] for sid in new_ids}, patterns=patterns,
               routes={k: v for k, v in table["routes"].items() if k in routes},
               note="CL-95 test slice of %s for BUG-112's journey; see build_bus_bug112.py" % Path(source).name)
    with gzip.open(target, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(out, f, separators=(",", ":"))
    print(f"{target.name}: {len(patterns)} of {len(table['patterns'])} patterns, {len(new_ids)} stops, "
          f"{target.stat().st_size // 1024} KB")


if __name__ == "__main__":
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else SOURCE)
