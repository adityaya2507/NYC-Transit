"""Read the bench.py output on stdin, ignoring Django startup messages."""
import json
import math
import sys

rows = [json.loads(line) for line in sys.stdin if line.startswith("{")]
assert [r["index"] for r in rows] == list(range(500))
for name, subset in [("all", rows), ("arrive_by", [r for r in rows if "arrive_by" in r["kind"]]),
                     ("other", [r for r in rows if "arrive_by" not in r["kind"]])]:
    times = sorted(r["ms"] for r in subset)
    print(name, len(times), [times[math.ceil(len(times) * p / 100) - 1] for p in (50, 95, 99, 100)])
print("total SQL", sum(r["queries"] for r in rows), "peak KiB", max(r["peak_kib"] for r in rows))
print("refusals", sum(r["refused"] for r in rows), "errors", [(r["index"], r["errors"]) for r in rows if r["errors"]])
