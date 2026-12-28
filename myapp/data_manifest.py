"""A2-09 / R10: a provenance manifest for the datasets bundled in myapp/data/.

For every bundled file: its size, SHA-256, where it came from (the file's own `source`/`sources` field, or the
build script that wrote it), the licence row in docs/licensing.md that covers it, when it was built or
retrieved, and the service dates it covers where the file has them. `python manage.py data_manifest --write`
records it in myapp/data/MANIFEST.json; `--check` (and the test suite) fails when a bundled file changed, was
added or was removed without the manifest being updated, so a data change can't land unnoticed.
Nothing here downloads anything or changes a provider.
"""
import gzip
import hashlib
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"
MANIFEST = DATA / "MANIFEST.json"

# Which docs/licensing.md row covers each file, and the command that rebuilds it. A new bundled file must be
# added here, or --check fails: provenance is never guessed.
KNOWN = {
    "bus.json.gz": ("Data: MTA static GTFS (buses by borough + MTA Bus Co)", "python manage.py build_bus_data"),
    "complexes.json": ("Data: data.ny.gov subway stations", "no build command: extracted from data.ny.gov 39hk-dx4f (complex_id) in CL-17, #51"),
    "elevators.json": ("Data: MTA elevator/escalator equipment list", "python manage.py build_elevators"),
    "exits.json": ("Data: data.ny.gov subway stations, entrances and exits", "python manage.py build_exits"),
    "land.json": ("Citi Bike: NYC City Planning Borough Boundaries", "python scripts/build_land.py"),
    "lirr.json.gz": ("Data: MTA static GTFS (LIRR)", "python manage.py build_lirr_data"),
    "mnr.json.gz": ("Data: MTA Metro-North static GTFS (D-012)", "python manage.py build_mnr_data"),
    "nycferry.json.gz": ("NYC Ferry static GTFS (IN-06)", "python manage.py build_nycferry_data"),
    "passages.json": ("Data: hand-kept passages (CL-62)", "no build command: hand-kept from the sources listed in the file (CL-62, #179)"),
    "route_paths.json": ("Data: MTA static GTFS (subway shapes)", "python manage.py build_map_data"),
    "stations.json": ("Data: data.ny.gov subway stations", "python manage.py import_stations"),
    "transfers.json": ("Data: MTA static GTFS (subway transfers.txt)", "python manage.py build_transfers"),
    "transit.json": ("Data: MTA static GTFS (subway)", "python manage.py build_transit_data"),
}
SKIP = {"MANIFEST.json", "timetable.json.gz"}  # the subway timetable is built at deploy time, never bundled (.gitignore)


def _bundled(path):
    """A data file we ship, not a temporary file of a save in progress (".bus.json.gz.x1y2.tmp") or a lock."""
    return path.is_file() and path.name not in SKIP and not path.name.startswith(".") \
        and not path.name.endswith((".tmp", ".lock"))


def _read(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        return json.load(f)


def _coverage(data):
    services = data.get("services") if isinstance(data, dict) else None
    if not isinstance(services, dict):
        return None
    days = []
    for s in services.values():
        if isinstance(s, dict):
            days += [d for d in (s.get("start"), s.get("end")) if d]
            days += [d for d in s.get("add", ()) if d]
    return [min(days), max(days)] if days else None


def describe(path):
    raw = path.read_bytes()
    data = _read(path)
    meta = data if isinstance(data, dict) else {}
    source = meta.get("source") or meta.get("sources")
    if isinstance(source, dict):
        source = sorted(source)
    licence, rebuild = KNOWN.get(path.name, (None, None))
    return {
        "bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "source": source,
        "built": meta.get("built") or meta.get("retrieved_at"),
        "covers": _coverage(meta),
        "licence": licence,
        "rebuild": rebuild,
    }


def build():
    files = sorted(p for p in DATA.iterdir() if _bundled(p))
    return {"note": "Written by `python manage.py data_manifest --write`. Do not edit by hand.",
            "files": {p.name: describe(p) for p in files}}


def problems(recorded=None):
    """What differs between the bundled files and the recorded manifest ([] when they match)."""
    if recorded is None:
        recorded = json.loads(MANIFEST.read_text()) if MANIFEST.exists() else {"files": {}}
    now = build()["files"]
    old = recorded.get("files", {})
    found = []
    for name in sorted(set(now) | set(old)):
        if name not in KNOWN:
            found.append(f"{name}: no licence row or rebuild command in data_manifest.KNOWN")
        if name not in old:
            found.append(f"{name}: bundled but not in MANIFEST.json")
        elif name not in now:
            found.append(f"{name}: in MANIFEST.json but no longer bundled")
        elif now[name]["sha256"] != old[name]["sha256"]:
            found.append(f"{name}: changed (sha256 {old[name]['sha256'][:12]} -> {now[name]['sha256'][:12]})")
        else:  # same bytes, but a recorded field (licence, rebuild, ...) no longer matches (Codex, #254)
            for field in sorted(set(now[name]) | set(old[name])):
                if now[name].get(field) != old[name].get(field):
                    found.append(f"{name}: {field} differs from MANIFEST.json ({old[name].get(field)!r} -> {now[name].get(field)!r})")
    return found


def write():
    MANIFEST.write_text(json.dumps(build(), indent=1, sort_keys=True) + "\n")
