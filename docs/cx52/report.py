"""Validate complete paired samples, then print nearest-rank tails."""
import json
import math
import statistics
import sys
from collections import Counter

from replay import KINDS


def check(rows):
    if len(rows) != 900:
        raise ValueError("Expected 300 journeys repeated three times")
    first = {}
    seen = set()
    for row in rows:
        pos, repeat = row["position"], row["repeat"]
        if (pos, repeat) in seen or pos not in range(300) or repeat not in range(3):
            raise ValueError("Duplicate or invalid sample")
        seen.add((pos, repeat))
        key = (row["index"], row["kind"])
        if first.setdefault(pos, key) != key or row["errors"]:
            raise ValueError(f"Invalid pair or failed journey check at {key}")
    if len({i for i, kind in first.values()}) != 300:
        raise ValueError("Duplicate fixture index")
    if Counter(k for i, k in first.values()) != Counter({k: 25 for k in KINDS}):
        raise ValueError("Unbalanced strata")


def summary(name, rows):
    ms = sorted(x["ms"] for x in rows)
    # Planned work excluded from engine counters for compatibility with the first capture.
    counted = [x for x in rows if x["kind"] != "planned_work"]
    print(name, len(rows), round(statistics.median(ms), 1), round(ms[math.ceil(.95 * len(ms))-1], 1),
          round(ms[-1], 1), round(statistics.median(x["cpu_ms"] for x in rows), 1),
          sum(x["queries"] for x in rows), sum(x["refused"] for x in rows),
          max(x["peak_kib"] for x in rows), sum(x["calls"] for x in counted) if counted else "-",
          round(sum(x["raptor_ms"] for x in counted) / 1000, 2) if counted else "-")


if __name__ == "__main__":
    load, *rows = map(json.loads, sys.stdin)
    check(rows)
    print(load)
    print("cohort n p50_ms p95_ms max_ms cpu_p50_ms sql refused peak_kib calls raptor_s")
    for i in range(3):
        summary(i, [r for r in rows if r["repeat"] == i])
    summary("warm", [r for r in rows if r["repeat"] or r["position"]])
    for kind in KINDS:
        summary(kind, [r for r in rows if r["kind"] == kind])
    grouped = {r["index"]: set() for r in rows}
    for r in rows:
        grouped[r["index"]].add(r["digest"])
    changed = sorted(i for i, group in grouped.items() if len(group) != 1)
    print("Changed option digests:", changed)
    if changed:
        sys.exit(1)
