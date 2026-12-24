"""Rebuild data/exits.json: every station's exits (stairs, escalators, elevators), with the
street corner each one comes out on, plus which stations form one complex.

    python manage.py build_exits --entrances i9wp-a4ja.json --corners NYC_Transit_Subway_Entrance_And_Exit_Data.csv

--entrances  the MTA's current "Subway Entrances and Exits" (data.ny.gov i9wp-a4ja), as JSON rows.
             It has station ids and complex ids, so exits land on the right station.
--corners    the older "NYC Transit Subway Entrance and Exit Data" CSV. It names the streets and
             the corner of each exit, and covers every borough, so it fills in the street names
             and any stations the first file doesn't have.

    python manage.py build_exits --entrances i9wp-a4ja.json --kinds-only

--kinds-only keeps the committed exits.json (its corners and street names come from the older CSV,
which the data workflow can't download) and only updates each exit's kind from the current entrance
rows, matched by its exact coordinates (CL-21).
"""
import csv
import json
import math
from collections import Counter
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from myapp.map_data import distance_km
from myapp.stations import catalog
from myapp.transit import misplaced_exits, without_misplaced

EXITS_PATH = Path(__file__).resolve().parents[2] / "data" / "exits.json"
MATCH_KM = 0.03  # an exit in both files within 30 m is the same exit
STATION_KM = 0.4  # an old-file station is matched to a catalog station within 400 m
SAME_EXIT_KM = 0.012  # two exits this close (one stair pair, say) are listed once
COORD_DECIMALS = 6
COMPASS = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"]
# Easements are stairs built into a building; station houses are street-level buildings.
KINDS = {
    "Stair": "stairs", "Easement - Street": "stairs", "Easement - Passage": "passage",
    "Station House": "building", "Escalator": "escalator", "Stair/Escalator": "escalator",
    "Elevator": "elevator", "Door": "building", "Walkway": "stairs", "Ramp": "ramp",
}
_KINDS_FOLDED = {k.casefold(): v for k, v in KINDS.items()}
UNKNOWN_KIND = "stairs"  # an entrance type we can't place is never offered to a step-free trip
# A combined type ("Stair/Ramp") is the most accessible kind in it: a ramp or elevator there is step-free (CL-21).
COMBINED_PREFERENCE = ("elevator", "ramp", "escalator", "building", "passage", "stairs")


def entrance_kind(raw, unknown=None):
    """The exits.json kind for an MTA entrance type. Words we don't know are added to `unknown` (a set)."""
    text = " ".join((raw or "").split())
    if not text:
        return UNKNOWN_KIND
    if text.casefold() in _KINDS_FOLDED:
        return _KINDS_FOLDED[text.casefold()]
    kinds = set()
    for part in (p.strip() for p in text.split("/")):
        kind = _KINDS_FOLDED.get(part.casefold())
        if kind:
            kinds.add(kind)
        elif part and unknown is not None:
            unknown.add(part)
    return next((k for k in COMBINED_PREFERENCE if k in kinds), UNKNOWN_KIND)


def compass(origin, point):
    """NE, SW...: which way `point` is from `origin`."""
    dy = point[0] - origin[0]
    dx = (point[1] - origin[1]) * 0.7566  # cos(40.7 deg): degrees of longitude are shorter here
    angle = (math.degrees(math.atan2(dx, dy)) + 360) % 360
    return COMPASS[int((angle + 22.5) // 45) % 8]


def _street_name(text):
    return " ".join((text or "").split())


def read_corners(path, unknown=None):
    """Old-file exits: [{lat, lon, kind, corner, streets, station: (lat, lon), routes: set}]."""
    found = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            try:
                lat, lon = float(row["Entrance Latitude"]), float(row["Entrance Longitude"])
                station = (float(row["Station Latitude"]), float(row["Station Longitude"]))
            except (KeyError, ValueError):
                continue
            routes = {r.split(".")[0] for k, r in row.items() if k.startswith("Route") and r}
            streets = " & ".join(s for s in (_street_name(row.get("North South Street")), _street_name(row.get("East West Street"))) if s)
            found.append({
                "lat": lat, "lon": lon, "kind": entrance_kind(row.get("Entrance Type"), unknown),
                "corner": (row.get("Corner") or "").strip().upper(), "streets": streets,
                "exit_only": (row.get("Exit Only") or "").strip().upper() == "YES",
                "station": station, "routes": routes,
            })
    return found


def build(entrances_path, corners_path, unknown=None, types=None):
    """`unknown` (a set) collects entrance types we can't place; `types` (a Counter) counts every raw type seen."""
    stations = {s["id"]: s for s in catalog()["stations"] if "lat" in s}
    old = read_corners(corners_path, unknown) if corners_path else []
    exits = {}  # station id -> [exit]
    complexes = {}

    def add(station_id, lat, lon, kind, corner, streets, entry=True):
        station = stations[station_id]
        here = (station["lat"], station["lon"])
        listed = exits.setdefault(station_id, [])
        corner = corner or compass(here, (lat, lon))
        if any(e["kind"] == kind and (distance_km((e["lat"], e["lon"]), (lat, lon)) <= SAME_EXIT_KM
                                      or (streets and e["streets"] == streets and e["corner"] == corner)) for e in listed):
            return
        listed.append({
            "kind": kind, "corner": corner, "streets": streets,
            "lat": round(lat, COORD_DECIMALS), "lon": round(lon, COORD_DECIMALS), "entry": entry,
        })

    covered = set()
    if entrances_path:
        for row in _entrance_rows(entrances_path):
            sid = row.get("station_id")
            if sid not in stations or (row.get("exit_allowed") or "").upper() != "YES":
                continue
            complexes[sid] = row.get("complex_id")
            lat, lon = float(row["entrance_latitude"]), float(row["entrance_longitude"])
            if types is not None:
                types[row.get("entrance_type") or ""] += 1
            # Borrow the street corner from the old file when it lists the same exit.
            twin = min(old, key=lambda o: distance_km((o["lat"], o["lon"]), (lat, lon)), default=None)
            if twin and distance_km((twin["lat"], twin["lon"]), (lat, lon)) > MATCH_KM:
                twin = None
            add(sid, lat, lon, entrance_kind(row.get("entrance_type"), unknown),
                twin["corner"] if twin else "", twin["streets"] if twin else "",
                (row.get("entry_allowed") or "").upper() == "YES")
            covered.add(sid)

    for o in old:
        # The catalog station this exit belongs to: nearby, sharing the most lines.
        near = [s for s in stations.values() if distance_km(o["station"], (s["lat"], s["lon"])) <= STATION_KM]
        if not near:
            continue
        best = max(near, key=lambda s: (len(o["routes"] & set(s["lines"])), -distance_km(o["station"], (s["lat"], s["lon"]))))
        if not o["routes"] & set(best["lines"]) or best["id"] in covered:
            continue
        add(best["id"], o["lat"], o["lon"], o["kind"], o["corner"], o["streets"], not o["exit_only"])

    for listed in exits.values():
        listed.sort(key=lambda e: (COMPASS.index(e["corner"]) if e["corner"] in COMPASS else 9, e["kind"]))
    return {
        "note": "Generated by `python manage.py build_exits`. Do not edit by hand.",
        "sources": ["https://data.ny.gov/d/i9wp-a4ja", "NYC Transit Subway Entrance and Exit Data (older data.ny.gov release, for street corners)"],
        "exits": exits,
        "complexes": {k: v for k, v in complexes.items() if v},
    }


def _entrance_rows(entrances_path):
    rows = json.loads(Path(entrances_path).read_text())
    return rows.get("rows", rows) if isinstance(rows, dict) else rows


def update_kinds(entrances_path, current, unknown=None, types=None):
    """(new exits.json dict, [(station id, lat, lon, old kind, new kind)]): `current` with each exit's kind
    taken from the entrance row at its exact coordinates. Exits with no such row are left as they are."""
    kinds = {}
    for row in _entrance_rows(entrances_path):
        if (row.get("exit_allowed") or "").upper() != "YES":
            continue
        try:
            point = (round(float(row["entrance_latitude"]), COORD_DECIMALS), round(float(row["entrance_longitude"]), COORD_DECIMALS))
        except (KeyError, TypeError, ValueError):
            continue
        if types is not None:
            types[row.get("entrance_type") or ""] += 1
        kinds[(row.get("station_id"), *point)] = entrance_kind(row.get("entrance_type"), unknown)
    changes, exits = [], {}
    for sid, listed in current["exits"].items():
        exits[sid] = []
        for e in listed:
            kind = kinds.get((sid, e["lat"], e["lon"]), e["kind"])
            if kind != e["kind"]:
                changes.append((sid, e["lat"], e["lon"], e["kind"], kind))
            exits[sid].append({**e, "kind": kind})
        exits[sid].sort(key=lambda e: (COMPASS.index(e["corner"]) if e["corner"] in COMPASS else 9, e["kind"]))
    return {**current, "exits": exits}, changes


class Command(BaseCommand):
    help = __doc__

    def add_arguments(self, parser):
        parser.add_argument("--entrances", help="data.ny.gov i9wp-a4ja rows (JSON)")
        parser.add_argument("--corners", help="Older entrance CSV with street names and corners")
        parser.add_argument("--kinds-only", action="store_true",
                            help="Keep the committed exits.json; only update kinds from --entrances")

    def handle(self, *args, **options):
        if not options["entrances"] and not options["corners"]:
            raise CommandError("Give --entrances, --corners or both.")
        if options["kinds_only"] and (options["corners"] or not options["entrances"]):
            raise CommandError("--kinds-only takes --entrances and no --corners.")
        unknown, types = set(), Counter()
        try:
            if options["kinds_only"]:
                data, changes = update_kinds(options["entrances"], json.loads(EXITS_PATH.read_text()), unknown, types)
                for change in changes:
                    self.stdout.write("Kind changed: station %s at %s,%s: %s -> %s" % change)
            else:
                data = build(options["entrances"], options["corners"], unknown, types)
        except (OSError, KeyError, ValueError) as exc:
            raise CommandError(str(exc)) from exc
        # An exit far from its station belongs to another one; both source files have some (BUG-59).
        stations = {s["id"]: s for s in catalog()["stations"]}
        for sid, e, km in misplaced_exits(data["exits"], stations):
            self.stdout.write(f"Dropped: station {sid} exit at {e['lat']},{e['lon']} ({e.get('streets') or 'no street'}) is {km:.2f} km away")
        data["exits"] = without_misplaced(data["exits"], stations)
        EXITS_PATH.write_text(json.dumps(data, separators=(",", ":")) + "\n")
        self.stdout.write(f"Exits for {len(data['exits'])} stations")
        self.stdout.write("Entrance types: " + ", ".join(f"{k or '(none)'} {v} -> {entrance_kind(k)}" for k, v in types.most_common()))
        if unknown:  # read as stairs, so never offered to a step-free trip; add them to KINDS
            self.stderr.write("Unknown entrance types (read as stairs): " + ", ".join(sorted(unknown)))
