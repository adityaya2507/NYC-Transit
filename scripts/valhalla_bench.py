"""IN-12: self-hosted Valhalla (pedestrian, bicycle) against the public OSRM foot router the app uses.

Run by .github/workflows/valhalla-bench.yml after it builds Valhalla tiles for New York City in CI.
For each origin-destination pair: distance, duration and response time from Valhalla (pedestrian and
bicycle) and from routing.openstreetmap.de (foot, what /api/walk/ uses today). Writes a Markdown table
to stdout and the job summary. Measures only; it changes nothing in the app.
"""
import json
import os
import statistics
import sys
import time
import urllib.request

VALHALLA = os.environ.get("VALHALLA_URL", "http://127.0.0.1:8002")
OSRM_FOOT = "https://routing.openstreetmap.de/routed-foot/route/v1/driving/"
PAIRS = [  # (label, (lat, lon), (lat, lon))
    ("Times Sq → Grand Central", (40.7580, -73.9855), (40.7527, -73.9772)),
    ("Penn Station → Herald Sq", (40.7506, -73.9935), (40.7497, -73.9877)),
    ("Union Sq → Washington Sq", (40.7359, -73.9911), (40.7308, -73.9973)),
    ("City Hall → DUMBO (bridge)", (40.7128, -74.0060), (40.7033, -73.9881)),
    ("Atlantic Terminal → Barclays Center", (40.6840, -73.9776), (40.6826, -73.9754)),
    ("Jamaica Center → Jamaica LIRR", (40.7022, -73.8010), (40.6990, -73.8084)),
    ("Fordham Rd → Botanical Garden", (40.8616, -73.8906), (40.8669, -73.8814)),
    ("St George → Richmond County Bank Ballpark", (40.6437, -74.0736), (40.6455, -74.0767)),
    ("Long Island City → Hunters Point South", (40.7447, -73.9485), (40.7418, -73.9613)),
    ("Williamsburg → Lower East Side (bridge)", (40.7140, -73.9614), (40.7150, -73.9843)),
]


def post(url, body, timeout=30):
    request = urllib.request.Request(url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
    started = time.perf_counter()
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read())
    return data, (time.perf_counter() - started) * 1000


def get(url, timeout=30):
    started = time.perf_counter()
    request = urllib.request.Request(url, headers={"User-Agent": "nyc-transit-class-project"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        data = json.loads(response.read())
    return data, (time.perf_counter() - started) * 1000


def valhalla(a, b, costing):
    try:
        data, ms = post(f"{VALHALLA}/route", {"locations": [{"lat": a[0], "lon": a[1]}, {"lat": b[0], "lon": b[1]}],
                                               "costing": costing, "units": "kilometers"})
        summary = data["trip"]["summary"]
        return summary["length"] * 1000, summary["time"] / 60, ms
    except Exception as error:  # noqa: BLE001
        print(f"valhalla {costing} failed: {error}", file=sys.stderr)
        return None, None, None


def osrm(a, b):
    try:
        data, ms = get(f"{OSRM_FOOT}{a[1]},{a[0]};{b[1]},{b[0]}?overview=false")
        route = data["routes"][0]
        return route["distance"], route["duration"] / 60, ms
    except Exception as error:  # noqa: BLE001
        print(f"osrm failed: {error}", file=sys.stderr)
        return None, None, None


MIN_ROUTED_SHARE = 0.8  # the benchmark fails unless Valhalla routes at least this share of the pairs, each way


def fmt(v, digits=0):
    return "—" if v is None else f"{v:,.{digits}f}"


def main():
    rows = ["| Trip | Valhalla walk m / min / ms | OSRM foot m / min / ms | Walk distance diff | Valhalla bike m / min / ms |",
            "|---|---|---|---|---|"]
    lat_v, lat_o, lat_b, diffs = [], [], [], []
    for label, a, b in PAIRS:
        vw, vb, o = valhalla(a, b, "pedestrian"), valhalla(a, b, "bicycle"), osrm(a, b)
        diff = None if vw[0] is None or o[0] is None else (vw[0] - o[0]) / o[0] * 100
        if diff is not None:
            diffs.append(abs(diff))
        lat_v += [vw[2]] if vw[2] else []
        lat_o += [o[2]] if o[2] else []
        lat_b += [vb[2]] if vb[2] else []
        rows.append(f"| {label} | {fmt(vw[0])} / {fmt(vw[1], 1)} / {fmt(vw[2])} | {fmt(o[0])} / {fmt(o[1], 1)} / {fmt(o[2])} | "
                    f"{fmt(diff, 1)}% | {fmt(vb[0])} / {fmt(vb[1], 1)} / {fmt(vb[2])} |")
    med = lambda xs: statistics.median(xs) if xs else None
    need = MIN_ROUTED_SHARE * len(PAIRS)
    local_ok = len(lat_v) >= need and len(lat_b) >= need
    text = ("### Valhalla (self-hosted, CI) vs OSRM foot (public)\n\n" + "\n".join(rows) + "\n\n"
            f"Median response: Valhalla walk {fmt(med(lat_v))} ms, bike {fmt(med(lat_b))} ms; OSRM foot (over the internet) {fmt(med(lat_o))} ms. "
            f"Median |walk distance difference|: {fmt(med(diffs), 1)}% over {len(diffs)} matched pairs (both routed). "
            f"Routed: Valhalla walk {len(lat_v)}/{len(PAIRS)}, bike {len(lat_b)}/{len(PAIRS)}, OSRM {len(lat_o)}/{len(PAIRS)}.\n\n"
            "Response times are end to end: Valhalla over loopback on the runner, OSRM over the internet, so they "
            "don't compare the engines' speed.\n"
            + ("" if len(lat_o) == len(PAIRS) else
               f"\n**External comparison incomplete:** OSRM answered {len(lat_o)}/{len(PAIRS)} (the public router, not ours).\n")
            + ("" if local_ok else
               f"\n**FAILED: local Valhalla routed walk {len(lat_v)}, bike {len(lat_b)} of {len(PAIRS)} "
               f"(need {need:.0f} each).**\n"))
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)
    return local_ok


DIAGNOSE = [  # trips whose bike route looked wrong; print why (IN-09b needs sensible bike times)
    ("Long Island City → Hunters Point South", (40.7447, -73.9485), (40.7418, -73.9613)),
]
DIAGNOSE_VARIANTS = [  # (label, bicycle costing options) to see which setting makes the detour
    ("default", {}),
    ("Hybrid bike", {"bicycle_type": "Hybrid"}),
    ("Mountain bike", {"bicycle_type": "Mountain"}),
    ("use_roads 1.0", {"use_roads": 1.0}),
    ("avoid_bad_surfaces 0", {"avoid_bad_surfaces": 0.0}),
    ("Hybrid, use_roads 1.0, avoid_bad_surfaces 0", {"bicycle_type": "Hybrid", "use_roads": 1.0, "avoid_bad_surfaces": 0.0}),
    # Run 51330375902: the destination snapped onto the NYC Ferry route (use=ferry) and the bike route took the
    # ferry from Greenpoint. Citi Bike rides never include a boat:
    ("use_ferry 0", {"use_ferry": 0.0}),
    ("use_ferry 0 + snap filter exclude_ferry", {"use_ferry": 0.0}, {"search_filter": {"exclude_ferry": True}}),
    ("snap filter exclude_ferry only", {}, {"search_filter": {"exclude_ferry": True}}),
]
NO_FERRY = {"use_ferry": 0.0}  # what bikeplan would send (IN-09b)
DIAGNOSE_NEARBY = [  # the same destination moved onto nearby streets, to separate snapping from routing
    ("Center Blvd & 51st Ave", (40.7429, -73.9597)),
    ("2nd St & 54th Ave", (40.7400, -73.9575)),
    ("Center Blvd & 57th Ave", (40.7395, -73.9603)),
]


def route_full(a, b, costing, options=None, location=None):
    body = {"locations": [{"lat": a[0], "lon": a[1], **(location or {})}, {"lat": b[0], "lon": b[1], **(location or {})}],
            "costing": costing, "units": "kilometers"}
    if options:
        body["costing_options"] = {costing: options}
    return post(f"{VALHALLA}/route", body)[0]


def maneuvers(data):
    lines = []
    for leg in data["trip"]["legs"]:
        for m in leg["maneuvers"]:
            names = ", ".join(m.get("street_names") or []) or "(no name)"
            lines.append(f"  - {m['length'] * 1000:,.0f} m · {names} · {m.get('travel_type', '')} · {m['instruction']}")
    return lines


def locate(point, costing):
    body = {"locations": [{"lat": point[0], "lon": point[1]}], "costing": costing, "verbose": True}
    data = post(f"{VALHALLA}/locate", body)[0]
    lines = []
    for edge in (data[0].get("edges") or [])[:4]:
        info = edge.get("edge_info") or {}
        e = edge.get("edge") or {}
        names = ", ".join(info.get("names") or []) or "(no name)"
        access = e.get("access") or {}
        lines.append(f"  - {names}: {edge.get('distance', 0):,.0f} m away, use={e.get('use')}, "
                     f"bike access fwd/back={access.get('bicycle')}, cycle_lane={e.get('cycle_lane')}, "
                     f"bike_network={e.get('bike_network')}, surface={e.get('surface')}")
        lines.append("    raw: `" + json.dumps(e, sort_keys=True)[:700] + "`")
    return lines or ["  - (no edges)"]


def diagnose():
    out = ["### Bike route diagnosis\n"]
    for label, a, b in DIAGNOSE:
        out.append(f"**{label}**\n")
        for costing in ("pedestrian", "bicycle"):
            try:
                data = route_full(a, b, costing)
                out.append(f"{costing}: {data['trip']['summary']['length'] * 1000:,.0f} m\n")
                out += maneuvers(data) + [""]
            except Exception as error:  # noqa: BLE001
                out.append(f"{costing} failed: {error}\n")
        for name, point in (("origin", a), ("destination", b)):
            try:
                out.append(f"Edges a bike can snap to near the {name}:")
                out += locate(point, "bicycle") + [""]
            except Exception as error:  # noqa: BLE001
                out.append(f"locate failed: {error}\n")
        out.append("| Bicycle costing | m | min |\n|---|---|---|")
        for vlabel, options, *location in DIAGNOSE_VARIANTS:
            try:
                data = route_full(a, b, "bicycle", options, location[0] if location else None)
                s = data["trip"]["summary"]
                ferry = any(m.get("travel_type") == "ferry" or "Ferry" in m.get("instruction", "")
                            for leg in data["trip"]["legs"] for m in leg["maneuvers"])
                out.append(f"| {vlabel} | {s['length'] * 1000:,.0f}{' (ferry)' if ferry else ''} | {s['time'] / 60:.1f} |")
            except Exception as error:  # noqa: BLE001
                out.append(f"| {vlabel} | failed: {error} | |")
        out.append("")
        out.append("| Destination moved to | bike m | walk m |\n|---|---|---|")
        for nlabel, point in DIAGNOSE_NEARBY:
            bike, walk = valhalla(a, point, "bicycle")[0], valhalla(a, point, "pedestrian")[0]
            out.append(f"| {nlabel} | {fmt(bike)} | {fmt(walk)} |")
        try:
            back = valhalla(b, a, "bicycle")[0]
            out.append(f"\nReverse direction (destination → origin) by bike: {fmt(back)} m\n")
        except Exception:  # noqa: BLE001
            pass
    out.append("\n| Trip | bike m (default) | bike m (use_ferry 0) | boat in route (default / use_ferry 0) |\n|---|---|---|---|")
    for label, a, b in PAIRS:
        row = []
        for options in ({}, NO_FERRY):
            try:
                data = route_full(a, b, "bicycle", options)
                boat = any("Ferry" in m.get("instruction", "") for leg in data["trip"]["legs"] for m in leg["maneuvers"])
                row.append((data["trip"]["summary"]["length"] * 1000, boat))
            except Exception:  # noqa: BLE001
                row.append((None, None))
        out.append(f"| {label} | {fmt(row[0][0])} | {fmt(row[1][0])} | {row[0][1]} / {row[1][1]} |")
    text = "\n".join(out) + "\n"
    print(text)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as f:
            f.write(text)


if __name__ == "__main__":
    ok = main()
    diagnose()
    sys.exit(0 if ok else 1)  # a run where the local engine routes nothing must not look successful (Codex, #49)
