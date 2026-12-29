"""Validate both CX-53 runs and summarize client-side measurements."""
from collections import defaultdict
import json
import math
from pathlib import Path
import statistics
import sys


def samples(path):
    for line in Path(path).read_text().splitlines():
        if line.startswith("System check identified no issues"):
            continue
        yield json.loads(line)


def summarize(name, rows, key):
    values = sorted(row[key] for row in rows)
    if len(values) != 20 or not all(math.isfinite(v) and v >= 0 for v in values):
        raise ValueError(f"Incomplete measurements for {name}")
    print(f"{name} | {statistics.median(values):.3f} | {values[18]:.3f} | "
          f"{statistics.median(row['cpu_ms'] for row in rows):.3f} | "
          f"{max(row['peak_kib'] for row in rows)}")


if __name__ == "__main__":
    tests = defaultdict(list)
    for row in samples(sys.argv[1]):
        tests[row["test"]].append(row)
    if len(tests) != 12:
        raise ValueError("Expected 12 regression tests")
    print("test | p50 ms | p95 ms | client CPU median ms | peak KiB")
    for name, rows in tests.items():
        summarize(name.rsplit(".test_", 1)[1], rows, "ms")
    if len(sys.argv) == 3:
        db = list(samples(sys.argv[2]))
        if len(db) != 40:
            raise ValueError("Incomplete Postgres replay")
        for capped in (False, True):
            rows = [r for r in db if r["capped"] is capped]
            if [r["cycle"] for r in rows] != list(range(20)):
                raise ValueError("Duplicate or missing Postgres cycles")
            for key in ("wall_ms", "recovery_ms"):
                summarize(f"{capped=} {key}", rows, key)
