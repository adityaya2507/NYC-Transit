"""Step-free trip safety (CL-12): which stations a wheelchair user can use right now, and a final
check that no planned trip breaks that.

A step-free trip may only board, get off, change or walk between platforms at a station that is
on the MTA's fully accessible list and whose accessible elevator is not out of service (the MTA
elevator/escalator feed, see elevators.py). The trip's own start and end are the exception: the
rider chose them, so they're allowed, and the answer warns about them (`not_step_free`).

The planners use `status()` while searching, and `journey_problems()` / `path_problems()` check
every trip again before it's shown. If a trip breaks the rule anyway, that's a bug: it's dropped
and logged, never shown.

We say we "considered elevator outages" only when that is true: the last refresh worked (or the
list we kept is under STALE_OUTAGES_SECONDS old), and every accessible-elevator outage in it could
be matched to one of our stations.
"""
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from . import buses as bus
from . import transit as tr

log = logging.getLogger(__name__)

# Outage data older than this isn't trusted: the trip says outages weren't checked.
STALE_OUTAGES_SECONDS = 30 * 60
# An outage the MTA has scheduled (isupcomingoutage = Y) counts for a trip if it starts before
# the trip could be over. Long enough for the longest trip we plan, with margin.
UPCOMING_LOOKAHEAD = timedelta(hours=3)
ELEVATOR = "Elevator"
LEVEL_ENTRANCE_KINDS = ("elevator", "ramp")  # entrances a wheelchair user can use


@dataclass
class Status:
    """What a step-free search needs to know about elevators right now."""
    blocked: set = field(default_factory=set)  # station ids whose accessible elevator is out
    known: bool = True  # True only if the outage data is fresh and complete
    unmatched: list = field(default_factory=list)  # outage station names we couldn't place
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
    for o in outages:
        if not _counts_at(o, depart):
            continue
        here = names.get(o["station"], [])
        hit = [s for s in here if not o["lines"] or set(o["lines"]) & set(s["lines"])]
        if not hit:
            # We can't tell which station this is, so we can't keep trips away from it.
            result.unmatched.append(o["station"])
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
    return tr.is_step_free(sid) and sid not in blocked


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
