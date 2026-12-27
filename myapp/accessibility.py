"""Step-free trip safety (CL-12): which stations a wheelchair user can use right now, and a final
check that no planned trip breaks that.

A step-free trip may only board, get off, change or walk between platforms at a station that is
on the MTA's fully accessible list and whose accessible elevator is not out of service (the MTA
elevator/escalator feed, see elevators.py). The trip's own start and end are the exception: the
rider chose them, so the planners may still use them, but then the option is graded
`not_step_free` (never labelled step-free) and the answer names them (`not_step_free`).

Every option shown on a step-free search carries a grade (`grade_options`):
- `verified`: every station it uses is usable now, outages were checked, and each station it enters
  or leaves from the street has an elevator or ramp entrance in our data (exits.json, or the MTA's
  elevator list, elevators.json). Only these get the
  "step_free" label.
- `unverified`: no station is known to be unusable, but we couldn't check outages (feed down,
  stale or unmatched) or we know of no step-free entrance at a station it uses from the street.
- `not_step_free`: it uses a station a wheelchair user can't use right now (only possible at an
  end the rider picked).
The answer's `step_free_status` is the best grade among the options (`none` if there are none),
so "no verified step-free route" is explicit rather than implied.

The planners use `status()` while searching, and `journey_problems()` / `path_problems()` check
every trip again before it's shown. If a trip breaks the rule anyway, that's a bug: it's dropped
and logged, never shown.

An outage only blocks a station when no identical twin elevator works (CL-27): the MTA marks some elevators
`redundant`, and build_elevators gives one "twins" only when another redundant elevator at the same stations
has the same `serving` text. Anything less certain blocks the station, as before.

We say we "considered elevator outages" only when that is true: the last refresh worked (or the
list we kept is under STALE_OUTAGES_SECONDS old), and every accessible-elevator outage in it could
be matched to one of our stations.
"""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import buses as bus
from . import nycferry
from . import transit as tr

log = logging.getLogger(__name__)

# Outage data older than this isn't trusted: the trip says outages weren't checked.
STALE_OUTAGES_SECONDS = 30 * 60
# An outage the MTA has scheduled (isupcomingoutage = Y) counts for a trip if it starts before
# the trip could be over. Long enough for the longest trip we plan, with margin.
UPCOMING_LOOKAHEAD = timedelta(hours=3)
ELEVATOR = "Elevator"
LEVEL_ENTRANCE_KINDS = ("elevator", "ramp")  # entrances a wheelchair user can use

# Grades of a step-free option (best first) and the label each one adds to the option.
VERIFIED, UNVERIFIED, NOT_STEP_FREE = "verified", "unverified", "not_step_free"
NO_ROUTE = "none"  # step_free_status when there is no option at all
GRADE_RANK = {VERIFIED: 0, UNVERIFIED: 1, NOT_STEP_FREE: 2}
GRADE_LABEL = {VERIFIED: "step_free", UNVERIFIED: "step_free_unverified", NOT_STEP_FREE: "not_step_free"}
# Why an option isn't verified.
STATION_NOT_STEP_FREE = "station_not_step_free"  # not on the accessible list, or its elevator is out
OUTAGES_UNKNOWN = "outages_unknown"  # the outage list was missing, stale or had unmatched entries
ENTRANCE_UNVERIFIED = "entrance_unverified"  # no elevator/ramp entrance in our data


@dataclass
class Status:
    """What a step-free search needs to know about elevators right now."""
    blocked: set = field(default_factory=set)  # station ids whose accessible elevator is out
    known: bool = True  # True only if the outage data is fresh and complete
    unmatched: list = field(default_factory=list)  # outage station names we couldn't place
    covered: list = field(default_factory=list)  # out elevators whose identical twin works (CL-27)
    reason: str = ""  # why `known` is False (for logs and tests)


def _name_index():
    names = {}
    for s in tr.catalog()["stations"]:
        for n in s.get("outage_names") or [s["name"]]:
            names.setdefault(n, []).append(s)
    return names


def _counts_at(outage, depart):
    """Does this outage matter for a trip leaving at `depart` (aware datetime)?"""
    if outage.get("type") != ELEVATOR or not outage.get("accessible_route"):
        return False  # escalators and non-accessible-route elevators don't change a step-free trip
    if not outage.get("upcoming"):
        return True  # out now. Estimated return times slip, so a later trip still avoids it.
    since = outage.get("since")
    if since is None:
        return False
    if since > depart + UPCOMING_LOOKAHEAD:
        return False
    back = outage.get("back")
    return back is None or back > depart


def has_working_twin(elevator, out):
    """Is there an identical elevator (the MTA's `redundant`, same stations, same `serving`: build_elevators)
    that isn't out too? `out` = equipment numbers out for this trip, now or scheduled."""
    return any(twin not in out for twin in elevator.get("twins") or ())


def status(depart=None):
    """The Status for a trip leaving at `depart` (aware datetime; default now)."""
    from . import elevators

    depart = depart or datetime.now(elevators.NEW_YORK)
    try:
        outages, warning = elevators.get_outages()
    except Exception as exc:  # never let the feed take trip planning down
        return Status(known=False, reason=f"outage feed failed: {exc}")
    result = Status()
    if warning:
        # The last refresh failed (get_outages never raises: it keeps the old list and says so).
        # The kept list is good enough for a short while, never for long.
        age = elevators.data_age_seconds()
        if age is None or age > STALE_OUTAGES_SECONDS:
            result.known, result.reason = False, warning
    names = _name_index()
    counted = [o for o in outages if _counts_at(o, depart)]
    out = {o.get("equipment") for o in counted}
    listed_all = tr.load_elevators()
    stations = tr.catalog()["stations"]
    for o in counted:
        # The elevator's own number says exactly where it is (BUG-62): names like "7 Av" or "Gun Hill Rd"
        # belong to two or three stations with shared lines, so a name would block all of them.
        listed = listed_all.get(o.get("equipment"), {})
        hit = [s for s in stations if s["id"] in listed.get("stations", ())]
        if not hit:  # an elevator missing from the MTA list: fall back to the station name and lines
            here = names.get(o["station"], [])
            hit = [s for s in here if not o["lines"] or set(o["lines"]) & set(s["lines"])]
        if not hit:
            # We can't tell which station this is, so we can't keep trips away from it.
            result.unmatched.append(o["station"])
            continue
        if has_working_twin(listed_all.get(o.get("equipment"), {}), out):
            result.covered.append(o.get("equipment"))  # same access from a working twin: the station stays usable
            continue
        result.blocked.update(s["id"] for s in hit)
    if result.unmatched:
        result.known = False
        result.reason = result.reason or f"unmatched outages: {', '.join(sorted(set(result.unmatched)))}"
        log.warning("elevator outages we couldn't match to a station: %s", sorted(set(result.unmatched)))
    return result


def usable(sid, blocked):
    """Can a wheelchair user board, get off, change or walk at this stop right now?"""
    if bus.is_node(sid):
        return True  # every MTA bus kneels and has a ramp
    if _is_landing(sid):
        return _landing_step_free(sid) and sid not in blocked
    return tr.is_step_free(sid) and sid not in blocked


def _is_landing(sid):
    """An NYC Ferry landing id ("NF87"). Landings are never in the MTA's station or elevator lists."""
    return isinstance(sid, str) and sid.startswith(nycferry.STATION_PREFIX)


def _landing_step_free(sid):
    """Step-free when NYC Ferry's own feed says so (wheelchair_boarding=1); an unknown landing is not (BUG-74)."""
    return bool(nycferry.network()["stations"].get(sid, {}).get("accessible"))


def journey_problems(journey, blocked, ends):
    """Stations a timetable journey (router.raptor) uses but a wheelchair user can't. [] = safe."""
    bad = []

    def check(sid, why):
        if sid not in ends and not usable(sid, blocked) and (sid, why) not in bad:
            bad.append((sid, why))

    for p in journey["parts"]:
        if p[0] == "ride":
            _, r, _trip, i, k = p
            check(r.stops[i], "board")
            check(r.stops[k], "get off")
        elif p[0] == "walk":
            check(p[1], "walk from")
            check(p[2], "walk to")
        elif p[0] == "start":
            check(p[1], "start")
    if journey.get("goal") is not None:
        check(journey["goal"], "end")
    return bad


def path_problems(path, blocked, ends):
    """The same check for a typical-times path (transit._search): every station you stand at."""
    bad = []
    for node, _minutes in path or []:
        if node[0] == "at" and node[1] not in ends and not usable(node[1], blocked):
            if (node[1], "stand") not in bad:
                bad.append((node[1], "stand"))
    return bad


def drop_unsafe(journeys, blocked, ends, check=journey_problems):
    """Keep only the trips that pass the check; log the rest (they mean a planner bug)."""
    kept = []
    for j in journeys:
        problems = check(j, blocked, ends)
        if problems:
            log.error("step-free check dropped a trip using %s", problems)
            continue
        kept.append(j)
    return kept


def used_ends(options):
    """Station ids where the shown trips start and finish riding (to warn about them)."""
    found = []
    for o in options:
        rides = [leg for leg in o.get("legs", []) if leg.get("kind") == "ride"]
        for leg, end in ((rides[0], "from"), (rides[-1], "to")) if rides else ():
            sid = (leg.get(end) or {}).get("id")
            if sid and sid not in found:
                found.append(sid)
    return found


def not_step_free(options, chosen_ends, blocked):
    """Names of trip ends the rider picked (or that we had to use) that aren't step-free right now."""
    names = []
    for sid in list(chosen_ends) + used_ends(options):
        if sid and not bus.is_node(sid) and not usable(sid, blocked):
            name = tr.station_name(sid)
            if name not in names:
                names.append(name)
    return names


def _ids(leg, *ends):
    return [sid for end in ends if (sid := (leg.get(end) or {}).get("id"))]


def stations_used(option):
    """Every station id an option boards, gets off, changes or walks at (in order, no repeats)."""
    found = []
    for leg in option.get("legs", []):
        ends = ("from", "to") if leg.get("kind") in ("ride", "walk") else ("at", "from", "to")
        for sid in _ids(leg, *ends):
            if sid not in found:
                found.append(sid)
    return found


def _complex(sid):
    return tr.load_exits()["complexes"].get(sid, sid)


def street_doors(option):
    """Stations the rider enters or leaves from the street: where the first ride starts, where the
    last one ends, and both ends of a walk between two stations that aren't one complex. (Changes
    inside a complex are assumed step-free between accessible platforms: the MTA data doesn't say.)"""
    legs = option.get("legs", [])
    rides = [leg for leg in legs if leg.get("kind") == "ride"]
    found = []
    if rides:
        found += _ids(rides[0], "from") + _ids(rides[-1], "to")
    for leg in legs:
        if leg.get("kind") == "walk":
            ids = _ids(leg, "from", "to")
            if len(ids) == 2 and _complex(ids[0]) != _complex(ids[1]):
                found += ids
    return [sid for i, sid in enumerate(found) if sid not in found[:i] and not bus.is_node(sid)]


def entrance_known(sid):
    """Do we know a step-free way in and out of this station? Stations with entrance data need an
    elevator or ramp in it, or a street elevator in the MTA's elevator list. Stations with none at all (the LIRR) rely on the agency's own
    accessible flag, which is already required by usable()."""
    return bool(tr.exits_for(sid, step_free=True)) or bool(tr.street_elevators(sid)) or not tr.exits_for(sid)


def elevator_places(option, blocked, known):
    """[{"station", "at": [street corners]}] for stations the rider enters or leaves from the street where
    we can't put the elevator on the map (no coordinates) but the MTA says in words where it is.
    Never for a station that isn't usable (not accessible, or an elevator is out now or during the
    trip: `blocked`), so we never send a rider to a broken elevator. If outages couldn't be checked
    (`known` False) each entry says so ("outages_unknown": True): the elevator may be out."""
    found = []
    for sid in street_doors(option):
        if not usable(sid, blocked):
            continue
        places = [p for p in tr.street_elevators(sid) if p]
        if places and not tr.exits_for(sid, step_free=True):
            entry = {"station": tr.station_name(sid), "at": places}
            if not known:
                entry["outages_unknown"] = True
            found.append(entry)
    return found


def grade(option, blocked, known):
    """{"status", "reasons", "stations": {reason: [names]}} for one step-free option."""
    names = lambda ids: [tr.station_name(sid) for sid in ids]
    bad = [sid for sid in stations_used(option) if not usable(sid, blocked)]
    doors = [sid for sid in street_doors(option) if sid not in bad and not entrance_known(sid)]
    reasons, where = [], {}
    if bad:
        reasons.append(STATION_NOT_STEP_FREE)
        where[STATION_NOT_STEP_FREE] = names(bad)
    if not known:
        reasons.append(OUTAGES_UNKNOWN)
    if doors:
        reasons.append(ENTRANCE_UNVERIFIED)
        where[ENTRANCE_UNVERIFIED] = names(doors)
    status = NOT_STEP_FREE if bad else UNVERIFIED if reasons else VERIFIED
    return {"status": status, "reasons": reasons, "stations": where}


def grade_options(options, blocked, known):
    """Grade every option (option["accessibility"]), give it its label, put the best-graded first
    (keeping the planner's order within a grade) and return the answer's step_free_status."""
    for o in options:
        o["accessibility"] = {**grade(o, blocked, known), "elevators": elevator_places(o, blocked, known)}
        labels = [label for label in o.get("labels", []) if label not in GRADE_LABEL.values()]
        o["labels"] = labels + [GRADE_LABEL[o["accessibility"]["status"]]]
    options.sort(key=lambda o: GRADE_RANK[o["accessibility"]["status"]])
    return options[0]["accessibility"]["status"] if options else NO_ROUTE
