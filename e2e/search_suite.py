"""Search regression suite: real NYC queries through the same code the search box uses
(the server search and the browser's own Photon search, merged), in a real browser.

    python e2e/search_suite.py https://nyc-transit-hub-bwtw.onrender.com [--out results.json]
        [--group GROUP] [--sample N] [--cache warm|cold] [--gate] [--baseline baseline.json]

Reports first-result and top-five accuracy (overall and per group), median and 95th-percentile
latency, and every provider problem the server reported. Queries are spaced 2.1 s apart to stay
under the site's own 30-searches-a-minute limit, so a full run takes about 27 minutes for the
current 769 cases (35 minutes at the 1,000-case target) and hits free providers throughout:
run it weekly or pre-release, off-peak, never per-PR in CI. Use --sample for a smoke subset.

A trailing space is appended to every query: it stops the browser treating the last word as
still-being-typed, matching what Enter searches for. It is kept deliberately and documented
here so runs stay comparable; autocomplete-as-typed is covered by keyboard tests instead.

Negative cases (empty key, null coordinates) pass when no result inside the NYC bounding box
is presented as a match, so a negative query must name somewhere clearly outside that box.
A case may carry a sixth element, its own radius in km, overriding the suite radius: the
line-specific station cases whose key is just the street number use 0.25 km, so the
same-numbered stop on another line a few hundred metres away does not count as right. The coordinates group bypasses search, so it is reported separately
and excluded from the headline accuracy and the gate.

With --gate the exit code is 1 when accuracy/latency floors or the baseline regression limits
fail, and 2 when provider problems exceed the invalid-run rate (rerun; do not block a release
on provider downtime). Without --gate a completed run exits 0, as before. An invalid selection
(unknown/empty group, coordinates-only, or a non-positive --sample) is rejected before the
browser opens and exits 2. A --sample at least as large as the number of groups represented
includes at least one case from every group.
"""
import argparse
import json
import math
import re
import random
import sys
from pathlib import Path

# Gate floors (MU-02, 2026-12-25). Named so a threshold change is a reviewed diff.
TOP5_FLOOR = 0.92
FIRST_FLOOR = 0.80
GROUP_MIN_CASES = 30
GROUP_TOP5_FLOOR = 0.85
GROUP_FIRST_FLOOR = 0.65
GROUP_FLOOR_OVERRIDES = {  # group: (first, top5)
    "spelling": (None, 0.80),
    "misspelling": (None, 0.80),
    "queens-hyphen": (None, 0.90),
    "negative": (0.90, 0.90),
}
PROVIDER_PROBLEM_INVALID_RATE = 0.05
COLD_MEDIAN_MS = 900
COLD_P95_MS = 2500
COLD_MAX_MS = 6000
BASELINE_FIRST_DROP = 0.02
BASELINE_GROUP_FIRST_DROP = 0.05
BASELINE_P95_WORSENING = 0.25
SAMPLE_SEED = 20261225
# NYC bounding box for negative cases: a result inside it presented as a match is a failure.
NYC_BBOX = (40.49, -74.27, 40.92, -73.68)  # lat_min, lon_min, lat_max, lon_max

RUN = """async ({cases, radius, bbox}) => {
  const ps = await import('/static/myapp/place-search.js?suite=' + Date.now());
  const km = (a, lat, lon) => { const k = Math.PI / 180; return 6371 * Math.hypot((lat - a.lat) * k, (lon - a.lon) * k * Math.cos(lat * k)); };
  const norm = (s) => (s || '').toLowerCase().replace(/[^a-z0-9]/g, '');
  const out = [];
  for (const [q, key, lat, lon, group, caseRadius] of cases) {
    const t0 = performance.now();
    let places = [], status = 'ok', degraded = '';
    const point = ps.parseCoordinates(q);
    if (point) places = [{ ...point, label: '' }];
    else {
      const { places: found, data } = await ps.searchPlaces(q + ' ');
      status = data.problem || data.status || 'ok';
      degraded = (data.degraded || []).join('+');
      places = found;
    }
    const ms = Math.round(performance.now() - t0);
    let first, top5;
    if (!key) {  // negative: pass iff nothing inside NYC is presented as a match
      const inNyc = places.some((p) => p.lat >= bbox[0] && p.lon >= bbox[1] && p.lat <= bbox[2] && p.lon <= bbox[3]);
      first = top5 = !inNyc;
    } else {
      const right = (p) => norm(`${p.name} ${p.label || ''} ${p.address || ''}`).includes(norm(key)) && (lat === null || km(p, lat, lon) <= (caseRadius ?? radius));
      const at = places.slice(0, 5).findIndex(right);
      first = at === 0;
      top5 = at >= 0;
    }
    out.push({ q, group, ms, status, degraded, first, top5, top: places[0] ? `${places[0].name} | ${places[0].label || ''}` : '' });
    await new Promise((r) => setTimeout(r, 2100));
  }
  return out;
}"""


def _norm(text):
    return re.sub(r"[^a-z0-9]", "", (text or "").lower())


def _km(lat1, lon1, lat2, lon2):
    k = math.pi / 180
    return 6371 * math.hypot((lat2 - lat1) * k, (lon2 - lon1) * k * math.cos(lat2 * k))


def is_right(name, label, address, lat, lon, case, default_radius):
    """Mirror of the browser matcher's `right` in RUN above, for fixture tests.

    Keep the two in step: normalised name/label/address contains the key, and
    the place lies within the case radius (sixth element) or the suite radius.
    """
    _query, key, case_lat, case_lon = case[:4]
    radius = case[5] if len(case) > 5 else default_radius
    if _norm(key) not in _norm(f"{name} {label or ''} {address or ''}"):
        return False
    return case_lat is None or _km(lat, lon, case_lat, case_lon) <= radius


def pct(values, p):
    values = sorted(values)
    return values[min(len(values) - 1, int(p * len(values)))] if values else None


def headline(rows):
    """Rows that count toward headline accuracy: everything except the coordinates group,
    which bypasses search entirely."""
    return [r for r in rows if r["group"] != "coordinates"]


def rate(rows, field):
    return sum(bool(r[field]) for r in rows) / len(rows) if rows else None


def provider_problems(rows):
    return sum(1 for r in rows if r["status"] not in ("ok", "no_match") or r["degraded"])


def summarise(rows):
    """Baseline-comparable summary of a run (also the --out / baseline file shape)."""
    head = headline(rows)
    times = [r["ms"] for r in head]
    groups = {}
    for group in sorted({r["group"] for r in head}):
        g = [r for r in head if r["group"] == group]
        groups[group] = {"n": len(g), "first": rate(g, "first"), "top5": rate(g, "top5")}
    return {
        "n": len(head),
        "first": rate(head, "first"),
        "top5": rate(head, "top5"),
        "median_ms": pct(times, .5),
        "p95_ms": pct(times, .95),
        "max_ms": max(times) if times else None,
        "provider_problem_rate": provider_problems(head) / len(head) if head else None,
        "groups": groups,
    }


def evaluate_gate(rows, baseline=None, cache="warm"):
    """Return (verdict, failures): verdict is 'pass', 'fail' or 'invalid'.

    'invalid' means provider problems were too frequent to judge accuracy; rerun rather
    than blocking a release. Latency floors apply only to declared cache-cold runs.
    """
    head = headline(rows)
    if not head:
        return "invalid", ["no headline rows to judge"]
    s = summarise(rows)
    if s["provider_problem_rate"] > PROVIDER_PROBLEM_INVALID_RATE:
        return "invalid", [
            f"provider problems on {s['provider_problem_rate']:.0%} of queries "
            f"(> {PROVIDER_PROBLEM_INVALID_RATE:.0%}): run invalid, rerun"]
    failures = []
    if s["top5"] < TOP5_FLOOR:
        failures.append(f"top-five {s['top5']:.0%} < {TOP5_FLOOR:.0%} floor")
    if s["first"] < FIRST_FLOOR:
        failures.append(f"first-result {s['first']:.0%} < {FIRST_FLOOR:.0%} floor")
    for group, g in s["groups"].items():
        first_floor, top5_floor = GROUP_FLOOR_OVERRIDES.get(
            group, (GROUP_FIRST_FLOOR, GROUP_TOP5_FLOOR))
        if g["n"] < GROUP_MIN_CASES and group not in GROUP_FLOOR_OVERRIDES:
            continue
        if first_floor is not None and g["first"] < first_floor:
            failures.append(f"{group} first {g['first']:.0%} < {first_floor:.0%} floor (n={g['n']})")
        if top5_floor is not None and g["top5"] < top5_floor:
            failures.append(f"{group} top-five {g['top5']:.0%} < {top5_floor:.0%} floor (n={g['n']})")
    if cache == "cold":
        for label, value, limit in (("median", s["median_ms"], COLD_MEDIAN_MS),
                                    ("p95", s["p95_ms"], COLD_P95_MS),
                                    ("slowest", s["max_ms"], COLD_MAX_MS)):
            if value is not None and value > limit:
                failures.append(f"cold-cache {label} latency {value} ms > {limit} ms")
    if baseline:
        b = baseline.get("summary_stats", baseline)
        if b.get("first") is not None and s["first"] < b["first"] - BASELINE_FIRST_DROP:
            failures.append(
                f"first-result {s['first']:.0%} dropped > {BASELINE_FIRST_DROP:.0%} "
                f"from baseline {b['first']:.0%}")
        for group, g in s["groups"].items():
            bg = (b.get("groups") or {}).get(group)
            if bg and bg.get("first") is not None and g["n"] >= GROUP_MIN_CASES \
                    and g["first"] < bg["first"] - BASELINE_GROUP_FIRST_DROP:
                failures.append(
                    f"{group} first {g['first']:.0%} dropped > {BASELINE_GROUP_FIRST_DROP:.0%} "
                    f"from baseline {bg['first']:.0%}")
        if b.get("p95_ms") and s["p95_ms"] and cache == "cold" \
                and s["p95_ms"] > b["p95_ms"] * (1 + BASELINE_P95_WORSENING):
            failures.append(
                f"p95 {s['p95_ms']} ms worsened > {BASELINE_P95_WORSENING:.0%} "
                f"from baseline {b['p95_ms']} ms")
    return ("fail" if failures else "pass"), failures


def select_cases(cases, group=None, sample=None):
    if sample is not None and sample < 1:
        raise ValueError("--sample must be a positive number of cases")
    if group:
        cases = [c for c in cases if c[4] == group]
    if sample is None or sample >= len(cases):
        return cases
    # Stratified smoke subset: fixed seed, proportional per group. Reserve one case
    # per group first, then allocate the remainder proportionally, so a sample at
    # least as large as the group count covers every group exactly once or more.
    rng = random.Random(SAMPLE_SEED)
    by_group = {}
    for c in cases:
        by_group.setdefault(c[4], []).append(c)
    pools = {g: rng.sample(by_group[g], len(by_group[g])) for g in sorted(by_group)}
    if sample < len(by_group):
        # Too few slots for one per group: cover as many groups as possible,
        # largest first (name breaks ties, so the choice stays deterministic).
        chosen = sorted(by_group, key=lambda g: (-len(by_group[g]), g))[:sample]
        return [pools[g][0] for g in sorted(chosen)]
    quotas = {g: 1 for g in by_group}
    while sum(quotas.values()) < sample:
        # Give the next slot to the group furthest below its proportional share.
        best, best_deficit = None, None
        for g in sorted(by_group):
            if quotas[g] >= len(by_group[g]):
                continue
            deficit = sample * len(by_group[g]) / len(cases) - quotas[g]
            if best_deficit is None or deficit > best_deficit:
                best, best_deficit = g, deficit
        quotas[best] += 1
    picked = []
    for g in sorted(by_group):
        picked += pools[g][:quotas[g]]
    return picked


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("--out")
    parser.add_argument("--group")
    parser.add_argument("--sample", type=int)
    parser.add_argument("--cache", choices=("warm", "cold"), default="warm",
                        help="declare cache state; latency floors apply only when cold")
    parser.add_argument("--gate", action="store_true",
                        help="exit 1 on gate failure, 2 on an invalid (provider-down) run")
    parser.add_argument("--baseline", help="baseline JSON from an accepted run's --out")
    args = parser.parse_args(argv)
    base = args.base.rstrip("/")
    suite = json.loads((Path(__file__).with_name("search_cases.json")).read_text())

    def invalid(reason):
        print(f"Gate: invalid\n- {reason}", file=sys.stderr)
        return 2

    # Reject an unusable selection before opening the browser (or spending any
    # provider calls): it can only produce an empty headline, which is invalid.
    if args.sample is not None and args.sample < 1:
        return invalid("--sample must be a positive number of cases")
    known_groups = {c[4] for c in suite["cases"]}
    if args.group and args.group not in known_groups:
        return invalid(f"unknown group {args.group!r} "
                       f"(known groups: {', '.join(sorted(known_groups))})")
    cases = select_cases(suite["cases"], group=args.group, sample=args.sample)
    if not cases:
        return invalid("selection is empty: no cases to judge")
    if not any(c[4] != "coordinates" for c in cases):
        return invalid("selection has no headline cases "
                       "(coordinates bypass search): no cases to judge")
    from playwright.sync_api import sync_playwright  # deferred: gate/tests need no browser
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.goto(base + "/plan/", wait_until="load")
        page.set_default_timeout(0)
        rows = page.evaluate(RUN, {"cases": cases, "radius": suite["radius_km"],
                                   "bbox": list(NYC_BBOX)})
        browser.close()
    head = headline(rows)
    s = summarise(rows)

    def pct_text(value):  # None when the browser returned no headline rows
        return "n/a" if value is None else f"{value:.0%}"

    def ms_text(value):
        return "n/a" if value is None else f"{value} ms"

    lines = [f"Search suite against {base}: {len(rows)} queries "
             f"({len(head)} headline, cache {args.cache})",
             f"First result right: {pct_text(s['first'])}; "
             f"in top five: {pct_text(s['top5'])}",
             f"Latency: median {ms_text(s['median_ms'])}, "
             f"95th percentile {ms_text(s['p95_ms'])}, slowest {ms_text(s['max_ms'])}",
             f"Provider problems reported: {provider_problems(head)}", "",
             "| group | queries | first | top five |", "| --- | --- | --- | --- |"]
    for group in sorted({r["group"] for r in rows}):
        g = [r for r in rows if r["group"] == group]
        lines.append(f"| {group} | {len(g)} | {sum(r['first'] for r in g)} | "
                     f"{sum(r['top5'] for r in g)} |")
    lines += ["", "Misses (not first):"] + [
        f"- {r['q']} → {r['top'] or 'nothing'}{' (in top five)' if r['top5'] else ''} "
        f"[{r['status']}{' ' + r['degraded'] if r['degraded'] else ''}]"
        for r in head if not r["first"]]
    verdict, failures = evaluate_gate(
        rows,
        baseline=json.loads(Path(args.baseline).read_text()) if args.baseline else None,
        cache=args.cache)
    lines += ["", f"Gate: {verdict}"] + [f"- {f}" for f in failures]
    print("\n".join(lines))
    if args.out:
        Path(args.out).write_text(json.dumps(
            {"summary": lines[:4], "summary_stats": s, "cache": args.cache,
             "gate": verdict, "gate_failures": failures, "rows": rows}, indent=1))
    if not args.gate:
        return 0
    return {"pass": 0, "fail": 1, "invalid": 2}[verdict]


if __name__ == "__main__":
    sys.exit(main())
