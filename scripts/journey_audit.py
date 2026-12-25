"""CX-26. Offline, fixed service dates. Read docs/journey-audit/README.md first."""
import argparse
import csv
import hashlib
import io
import json
import os
import random
import sys
import zipfile
from bisect import bisect_left
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
NY = ZoneInfo("America/New_York")
PIN = "acb122715bd90aeacf61f4559722ccf0b7de9c63317200a6dd7480246488f1e6"
SEED = 20261225
HUBS = {"164", "318", "27", "338", "40", "402", "465", "469", "198", "330", "501", "279"}
DAY = 86400
HORIZON = 6 * 3600
ALIASES = {"6X": "6", "7X": "7", "FX": "F"}
TERMINALS = {"501", "330"}


def sample(stations):
    pools = defaultdict(list)
    for sid, s in sorted(stations.items()):
        pools[s["borough"]].append(sid)
    assert len(pools) == 5
    seen = set()
    cases = []
    for cohort, count, seed in [("audit", 4, SEED), ("holdout", 1, SEED + 1)]:
        rng = random.Random(seed)
        for i in range(count):
            for a in sorted(pools):
                for b in sorted(pools):
                    starts = pools[a]
                    if i == 0 and a != b and set(starts) & HUBS:
                        starts = sorted(set(starts) & HUBS)
                    choices = [(s, t) for s in starts for t in pools[b]
                               if s != t and (s, t) not in seen]
                    s, t = rng.choice(choices)
                    seen.add((s, t))
                    island = a != b and "Staten Island" in (a, b)
                    clock = "13:15" if island else rng.choice(["08:15", "13:15", "17:30", "23:10"])
                    date = "2027-01-09" if island else "2026-12-29"
                    cases.append(dict(id=len(cases)+1, cohort=cohort, seed=seed, start=s, goal=t,
                                      pair=a+" → "+b, hub=s in HUBS or t in HUBS,
                                      depart=date+"T"+clock+":00-05:00"))
    return cases


def rows(z, name):
    with z.open(name + ".txt") as f:
        yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8-sig"))


def seconds(value):
    h, m, s = map(int, value.split(":"))
    return h * 3600 + m * 60 + s


def active(z, day):
    key = day.strftime("%Y%m%d")
    field = "monday tuesday wednesday thursday friday saturday sunday".split()[day.weekday()]
    ids = {r["service_id"] for r in rows(z, "calendar")
           if r["start_date"] <= key <= r["end_date"] and r[field] == "1"}
    for r in rows(z, "calendar_dates"):
        if r["date"] == key:
            (ids.add if r["exception_type"] == "1" else ids.discard)(r["service_id"])
    if not ids:
        raise ValueError("No service on " + key)
    return ids


def network(z, stations):
    # Independent raw GTFS reader. No app timetable, graph or routing helpers.
    ids = {g: sid for sid, s in stations.items() for g in s["gtfs_stop_ids"]}
    links = defaultdict(dict)
    for r in rows(z, "transfers"):
        a, b = ids.get(r["from_stop_id"]), ids.get(r["to_stop_id"])
        if a and b and r["transfer_type"] == "2":
            links[a][b] = max(60, int(r["min_transfer_time"]))
    trips = {r["trip_id"]: (r["service_id"], ALIASES.get(r["route_id"], r["route_id"]))
             for r in rows(z, "trips")}
    stops = defaultdict(list)
    for r in rows(z, "stop_times"):
        raw = r["stop_id"]
        stops[r["trip_id"]].append((int(r["stop_sequence"]), ids.get(raw.rstrip("NS")),
                                    seconds(r["arrival_time"]), seconds(r["departure_time"]), raw[-1]))
    edges = defaultdict(list)
    for trip, seq in stops.items():
        service, route = trips[trip]
        seq.sort()
        for x, y in zip(seq, seq[1:]):
            if x[1] and y[1] and x[1] != y[1]:
                edges[service].append((x[3], y[2], trip, x[1], y[1], route, x[4], y[3]))
    return links, edges


def connections(z, edges, date):
    result = []
    for offset in (-1, 0, 1):
        for service in active(z, date + timedelta(days=offset)):
            for t, u, trip, a, b, line, direction, leave in edges[service]:
                t, u = t + offset * DAY, u + offset * DAY
                if 0 <= t < DAY + HORIZON:
                    result.append((t, u, (offset, trip), a, b, line, direction, leave + offset * DAY))
    if date.weekday() == 5:
        # Scenario only. No official sailing times in this GTFS archive.
        for t in range(0, DAY, 1800):
            for a, b in [("501", "330"), ("330", "501")]:
                result.append((t, t+1500, (0, "boat"+a+str(t)), a, b, "SIF", "?", t+1500))
    return sorted(result)


def scan(edges, links, start, goal, when):
    """Earliest arrival by scanning departures. Keep on-board and transfer labels separate."""
    ready = {start: (when, [])}
    riding = {}
    best = None
    for i in range(bisect_left(edges, (when,)), len(edges)):
        t, u, trip, a, b, line, direction, _ = edges[i]
        if t > when + HORIZON or (best and t >= best[-1][4]):
            break
        if trip in riding and riding[trip][-1][2] == a:
            old = riding[trip]
            path = old[:-1] + [(line, old[-1][1], b, old[-1][3], u, direction)]
        elif a in ready and ready[a][0] <= t:
            path = ready[a][1] + [(line, a, b, t, u, direction)]
        else:
            continue
        riding[trip] = path
        if b == goal and (not best or u < best[-1][4]):
            best = path
        changes = {b: 600} if b in TERMINALS else {}
        changes.update(links.get(b, {}))
        for target, wait in changes.items():
            if b in TERMINALS or target in TERMINALS:
                wait = max(wait, 600)
            if target not in ready or u + wait < ready[target][0]:
                ready[target] = (u + wait, path)
    return best


def measure(z, cases, stations, output):
    from myapp import planner, timetable
    table = timetable.Timetable(timetable.compile_gtfs(z))
    links, services = network(z, stations)
    for day in sorted({c["depart"][:10] for c in cases}):
        date = datetime.fromisoformat(day).date()
        edges = connections(z, services, date)
        raw = defaultdict(set)
        for t, u, trip, a, b, line, direction, leave in edges:
            # The planner uses departure times at intermediate and final stops.
            raw[a, b, line, direction, t, leave].add(trip)
        for c in cases:
            if not c["depart"].startswith(day):
                continue
            moment = datetime.fromisoformat(c["depart"]).astimezone(NY)
            midnight = int(moment.replace(hour=0, minute=0).timestamp())
            when = int(moment.timestamp()) - midnight
            ref = scan(edges, links, c["start"], c["goal"], when)
            answer = planner.plan_timed(start=c["start"], goal=c["goal"], depart=moment, live=False,
                                        table=table, avoid=["bus", "rail"])
            opts = []
            for o in (answer or {}).get("options", []):
                rides = [leg for leg in o["legs"] if leg["kind"] == "ride"]
                issues = []
                if not rides or o["leave_at"] < moment.timestamp() or o["arrive_at"] < o["leave_at"]:
                    issues.append("timeline")
                prev = o["leave_at"]
                for leg in rides:
                    if not prev <= leg["depart"] <= leg["arrive"] <= o["arrive_at"]:
                        issues.append("chronology")
                    prev = leg["arrive"]
                    if leg["route"] == "SIF":
                        issues.append("ferry unverified")
                        continue
                    matches = None
                    for x, y in zip(leg["stops"], leg["stops"][1:]):
                        key = (x["id"], y["id"], leg["route"], leg["direction"],
                               x["time"]-midnight, y["time"]-midnight)
                        candidates = raw.get(key, set())
                        matches = candidates if matches is None else matches & candidates
                    if not matches:
                        issues.append("check GTFS trip")
                if rides:
                    if rides[0]["from"]["id"] != c["start"] or rides[-1]["to"]["id"] != c["goal"]:
                        issues.append("verify access walk")
                    for x, y in zip(rides, rides[1:]):
                        wait = links.get(x["to"]["id"], {}).get(y["from"]["id"])
                        if wait is None:
                            issues.append("verify transfer walk")
                        elif y["depart"] - x["arrive"] < wait:
                            issues.append("check transfer time")
                if o["walk_m"]:
                    issues.append("verify walking")
                if o["transfers"] != len(rides) - 1:
                    issues.append("check transfers")
                if not issues and rides:
                    expected = 0 if all(r["route"] == "SI" and
                                        {r["from"]["id"], r["to"]["id"]}.isdisjoint({"501", "502"})
                                        for r in rides) else 3
                    if o["fare"]["total"] != expected:
                        issues.append("check fare")
                opts.append(dict(arrival=o["arrive_at"]-midnight, leave=o["leave_at"]-midnight,
                                 transfers=o["transfers"], walk_m=o["walk_m"], fare=o["fare"]["total"],
                                 rides=[[r["route"], r["from"]["id"], r["to"]["id"], r["direction"],
                                         r["depart"]-midnight, r["arrive"]-midnight] for r in rides],
                                 flags=sorted(set(issues))))
            result = dict(**c, when=when, reference=ref, options=opts)
            print(json.dumps(result, ensure_ascii=False), file=output, flush=True)


def comparison(row):
    ref, options = row["reference"], row["options"]
    boat = any(leg[0] == "SIF" for leg in ref or [])
    result = dict(id=row["id"], pair=row["pair"], time=row["depart"][11:16],
                  mode="ferry scenario" if boat else "rail transit",
                  period="rush" if row["depart"][11:16] in {"08:15", "17:30"} else "off-peak",
                  coverage="scenario" if boat else "scheduled" if ref else "unverified",
                  actionable=False, gap=None, percent=None, alternative=False, reason="")
    if not ref or not options:
        result["reason"] = "missing reference" if not ref else "no itinerary"
        return result
    duration = ref[-1][4] - row["when"]
    if duration <= 0:
        raise ValueError("nonpositive reference duration")
    first = options[0]
    gap = first["arrival"] - ref[-1][4]
    result.update(gap=round(gap/60, 2), percent=round(100*gap/duration, 2),
                  duration_band="<30" if duration < 1800 else "30–60" if duration <= 3600 else ">60",
                  transfer_delta=first["transfers"] - len(ref) + 1,
                  walking_m=first["walk_m"], fare=first["fare"],
                  reason=", ".join(first["flags"]),
                  actionable=not boat and not first["flags"])
    if not boat:
        result["alternative"] = any(not o["flags"] and o["arrival"]-ref[-1][4] <= max(600, .2*duration)
                                    for o in options[1:])
        for key, limit in [("within5", 300), ("within10", 600),
                           ("within10pct", .1*duration), ("within20pct", .2*duration),
                           ("competitive", max(600, .2*duration))]:
            result[key] = result["actionable"] and gap <= limit
    return result


def report(records):
    from statistics import median
    from math import ceil

    results = [comparison(row) for row in records]

    def stats(group):
        eligible = [r for r in group if r["coverage"] == "scheduled"]
        gaps = sorted(r["gap"] for r in eligible if r["gap"] is not None)
        rates = {k: sum(bool(r.get(k)) for r in eligible) for k in
                 ("actionable", "within5", "within10", "within10pct", "within20pct", "competitive", "alternative")}
        return dict(total=len(group), scheduled=len(eligible), counts=rates,
                    median_gap=median(gaps) if gaps else None,
                    p90_gap=gaps[ceil(.9*len(gaps))-1] if gaps else None)

    groups = {}
    for field in ("pair", "duration_band", "mode", "period", "time", "coverage"):
        groups[field] = {v: stats([r for r in results if r.get(field, "?") == v])
                         for v in sorted({r.get(field, "?") for r in results})}
    ranked = [r for r in results if r["coverage"] == "scheduled" and r["gap"] is not None]
    return dict(summary=stats(results), groups=groups,
                worst=sorted(ranked, key=lambda r: -r["gap"])[:10], results=results)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("zip", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--holdout", action="store_true")
    args = p.parse_args()
    if hashlib.sha256(args.zip.read_bytes()).hexdigest() != PIN:
        p.error("expected pinned schedule, do not mix reference versions")
    sys.path.insert(0, str(ROOT))
    os.environ.update(DJANGO_SETTINGS_MODULE="nyctransit.settings", TIMETABLE_DOWNLOAD="0",
                      DATABASE_URL="", OLD_DATABASE_URL="", SQLITE_PATH=":memory:")
    import django
    django.setup()
    from myapp import planner, stations
    catalog = {s["id"]: s for s in stations.catalog()["stations"]}
    cohort = "holdout" if args.holdout else "audit"
    cases = [c for c in sample(catalog) if c["cohort"] == cohort]
    saved = ROOT / "docs/journey-audit" / ("holdout.jsonl" if args.holdout else "baseline.jsonl")
    fixed = [json.loads(line) for line in saved.read_text().splitlines()]
    if len(fixed) != len(cases) or any(
            any(row[k] != v for k, v in c.items()) for row, c in zip(fixed, cases)):
        p.error("station inventory or sampling changed, do not compare different cohorts")
    with patch("socket.socket.connect", side_effect=AssertionError("offline")), \
            patch("socket.getaddrinfo", side_effect=AssertionError("offline")), \
            patch.object(planner, "EXTRA_SEARCH_BUDGET_SECONDS", float("inf")), \
            zipfile.ZipFile(args.zip) as z, args.output.open("x") as output:
        measure(z, cases, catalog, output)
    records = sorted((json.loads(line) for line in args.output.read_text().splitlines()), key=lambda r: r["id"])
    if not args.holdout and [r["reference"] for r in records] != [r["reference"] for r in fixed]:
        p.error("reference changed, do not score as a paired run")
    with Path(str(args.output)+".report.json").open("x") as output:
        json.dump(report(records), output, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
