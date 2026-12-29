"""Rules every planned trip must obey, and a repeatable set of 2,150 New York journeys to check them on (CL-17, CL-34, CL-38).

    python manage.py check_journeys            # all of them (about 5 minutes)
    python manage.py check_journeys --every 8  # a quick sample (the normal test suite runs this one)

The journeys use the 2017 test timetable, so they don't depend on the network or on today's service.
They're picked at random with a fixed seed: the same set every time, across all five boroughs. This
checks that answers make sense, not that they match what the MTA or another app would suggest.
"""
import random
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from unittest import mock

from . import landmass, planner, timetable
from . import transit as tr
from .map_data import distance_km

TIMETABLE = Path(__file__).with_name("testdata") / "timetable_2017.json.gz"
SEED = 20261223
WEDNESDAY, SATURDAY, SUNDAY = 12, 15, 16  # July 2017
INDEPENDENCE_DAY = 4  # Tue 4 July 2017: the A and B divisions run their Saturday service
MIN_CHANGE_SECONDS = 60
MAX_WAIT_SECONDS = 45 * 60  # between two trains, except overnight
MAX_EARLY_SECONDS = 60 * 60  # an arrive-by trip shouldn't get there more than an hour early, except overnight
ROUNDING_MINUTES = 1.5
TIMELINE_SLACK_SECONDS = 90  # leg minutes are rounded to 0.1 min; this allows for that and a minute more (CL-59)
WALKABLE_M = 2000  # two addresses this close may get "no train trip" (walking is quicker): not wrong
SUSPENDABLE = ["1", "2", "4", "6", "7", "A", "C", "E", "F", "N", "Q", "R", "L", "D"]
COUNTS = {"depart": 120, "overnight": 80, "arrive_by": 120, "step_free": 80, "disrupted": 60, "weekend": 40,
          "address": 40, "railroad": 20, "planned_work": 40,
          # CL-34: appended so the 600 journeys above keep their random draws.
          "holiday": 40, "weekend_overnight": 40, "arrive_by_weekend": 40, "step_free_arrive_by": 30,
          "step_free_disrupted": 30, "short_walk": 40, "excluded_line": 40, "preferred_line": 30,
          "big_complex": 60, "address_overnight": 30, "planned_work_night": 40, "railroad_weekend": 20,
          "disrupted_weekend": 30,
          # CL-34, second batch (Aditya: 2,000 journeys, every borough, airports), again appended.
          "borough_pair": 200, "airport_jfk_to": 40, "airport_jfk_from": 40, "airport_lga": 40,
          "depart_more": 200, "arrive_by_more": 120, "step_free_more": 80, "overnight_more": 80,
          "disrupted_more": 60, "planned_work_more": 60, "address_more": 60, "delayed_only": 40,
          # CL-38: planned work with replacement shuttle buses, appended last.
          "planned_work_shuttle": 60}
BOROUGH_PAIR_EACH = 8  # journeys for every ordered pair of the five boroughs (5 x 5 x 8 = 200)
JFK_TERMINALS = (40.6413, -73.7781)  # between Terminals 4 and 5
LGA_TERMINALS = (40.7744, -73.8726)  # Terminal B
AIRPORT_SPREAD = (.003, .004)  # lat, lon: anywhere around the terminal area
SHORT_WALK_M = 400  # "short_walk" journeys: the rider walks at most this far to the first stop and from the last
BIG_COMPLEX_STATIONS = 3  # "big_complex" journeys start or end in a complex joining at least this many stations
PLANNED_WORK_STATIONS = (3, 7)  # a weekend suspension closes this many stations in a row (from, to)


@dataclass
class Case:
    kind: str
    ask: dict  # keyword arguments for planner.plan_timed
    blocked: frozenset = frozenset()  # stations whose elevator is out

    def __str__(self):
        shown = {k: (v.strftime("%a %H:%M") if isinstance(v, datetime) else v) for k, v in self.ask.items()}
        return f"{self.kind} {shown}"


def load_timetable():
    return timetable.Timetable(timetable._read(TIMETABLE))


def cases(table):
    rnd = random.Random(SEED)
    served = {s for p in table.patterns for s in p["stops"]}
    boroughs = defaultdict(list)
    for s in tr.catalog()["stations"]:
        if s["id"] in served and "lat" in s:
            boroughs[s["borough"]].append(s["id"])
    names = sorted(boroughs)

    def pair(accessible=False):
        while True:
            a, b = (rnd.choice([x for x in boroughs[rnd.choice(names)] if not accessible or tr.is_step_free(x)] or [None]) for _ in "ab")
            if a and b and not tr.same_complex(a, b):
                return {"start": a, "goal": b}

    def at(day, hours):
        return datetime(2017, 7, day, rnd.choice(hours), rnd.randrange(60), tzinfo=timetable.NEW_YORK)

    def point(sid):  # somewhere within a few blocks of a station
        s = tr.station(sid)
        return (round(s["lat"] + rnd.uniform(-.004, .004), 5), round(s["lon"] + rnd.uniform(-.005, .005), 5))

    out = []
    for _ in range(COUNTS["depart"]):
        out.append(Case("depart", {**pair(), "depart": at(WEDNESDAY, [6, 8, 11, 14, 17, 20])}))
    for _ in range(COUNTS["overnight"]):
        late = at(rnd.choice([WEDNESDAY, SATURDAY - 1, SATURDAY]), [23]) + timedelta(minutes=rnd.randrange(300))
        out.append(Case("overnight", {**pair(), "depart": late}))
    for _ in range(COUNTS["arrive_by"]):
        out.append(Case("arrive_by", {**pair(), "arrive_by": at(WEDNESDAY, [1, 7, 9, 13, 18, 22])}))
    accessible = sorted(s for v in boroughs.values() for s in v if tr.is_step_free(s))
    for _ in range(COUNTS["step_free"]):
        ask = pair(accessible=True)
        out_of_order = frozenset(rnd.sample(accessible, 10)) - set(ask.values())
        out.append(Case("step_free", {**ask, "step_free": True, "depart": at(WEDNESDAY, [9, 17])}, out_of_order))
    for _ in range(COUNTS["disrupted"]):
        a, b, late = rnd.sample(SUSPENDABLE, 3)
        problems = {a: "Suspended", b: "Suspended", late: "Delays"}
        out.append(Case("disrupted", {**pair(), "depart": at(WEDNESDAY, [9, 17]), "problems": problems}))
    for _ in range(COUNTS["weekend"]):
        out.append(Case("weekend", {**pair(), "depart": at(rnd.choice([SATURDAY, SUNDAY]), [8, 13, 21])}))
    for _ in range(COUNTS["address"]):
        ends = pair()
        out.append(Case("address", {"location": point(ends["start"]), "goal_point": point(ends["goal"]),
                                    "depart": at(WEDNESDAY, [8, 12, 18])}))
    for _ in range(COUNTS["railroad"]):
        out.append(Case("railroad", {**pair(), "modes": ["subway", tr.LIRR], "depart": at(WEDNESDAY, [8, 12, 18])}))
    # CL-28: weekend work closes a stretch of one line (no trains between two stations). Last, so the
    # random draws above (and the journeys they pick) stay the same.
    patterns = defaultdict(list)
    for p in table.patterns:
        if p["route"] in SUSPENDABLE and len(p["stops"]) > PLANNED_WORK_STATIONS[1]:
            patterns[p["route"]].append(p["stops"])
    for _ in range(COUNTS["planned_work"]):
        line = rnd.choice(sorted(patterns))
        stops = rnd.choice(patterns[line])
        size = rnd.randint(*PLANNED_WORK_STATIONS)
        first = rnd.randrange(1, len(stops) - size)  # at least one open station on each side
        closed = frozenset(stops[first:first + size])
        # From one side of the closed stretch to the other, on that line: the trip the work gets in the way of.
        ends = {"start": rnd.choice(stops[:first]), "goal": rnd.choice(stops[first + size:])}
        if ends["start"] in closed or ends["goal"] in closed or tr.same_complex(ends["start"], ends["goal"]):
            ends = pair()  # a pattern that passes a station twice: any trip instead
        out.append(Case("planned_work", {**ends, "depart": at(rnd.choice([SATURDAY, SUNDAY]), [9, 14, 20]),
                                         "suspensions": {"segments": {line: closed}}}))
    out += _more_cases(rnd, pair, at, point, accessible, patterns)
    out += _second_batch(rnd, pair, at, point, accessible, patterns, boroughs, names)
    out += _shuttle_batch(rnd, pair, at, patterns)
    return out


def _shuttle_batch(rnd, pair, at, patterns):
    """CL-38: a closed stretch whose alert offers shuttle buses, and a trip across it or into it."""
    out = []
    for _ in range(COUNTS["planned_work_shuttle"]):
        line = rnd.choice(sorted(patterns))
        stops = rnd.choice(patterns[line])
        size = rnd.randint(*PLANNED_WORK_STATIONS)
        first = rnd.randrange(1, len(stops) - size)
        closed = frozenset(stops[first:first + size])
        # Across the stretch, or to a station inside it (only the shuttle stops there).
        goal = rnd.choice(stops[first + size:] if rnd.random() < 0.5 else stops[first:first + size])
        ends = {"start": rnd.choice(stops[:first]), "goal": goal}
        if ends["start"] in closed or tr.same_complex(ends["start"], ends["goal"]):
            ends = pair()
        out.append(Case("planned_work_shuttle", {**ends, "depart": at(rnd.choice([SATURDAY, SUNDAY]), [9, 14, 20, 23]),
                                                 "suspensions": {"segments": {line: closed}, "shuttles": {line: closed}}}))
    return out


def _more_cases(rnd, pair, at, point, accessible, patterns):
    """CL-34: holidays, weekend nights, step-free with problems, rider preferences and big complexes.
    Drawn after the CL-17 and CL-28 journeys, from the same random stream, so those don't change."""
    out = []
    for _ in range(COUNTS["holiday"]):
        out.append(Case("holiday", {**pair(), "depart": at(INDEPENDENCE_DAY, [8, 12, 17, 22])}))
    for _ in range(COUNTS["weekend_overnight"]):
        late = at(rnd.choice([SATURDAY, SUNDAY]), [1, 2, 3, 4])
        out.append(Case("weekend_overnight", {**pair(), "depart": late}))
    for _ in range(COUNTS["arrive_by_weekend"]):
        out.append(Case("arrive_by_weekend", {**pair(), "arrive_by": at(rnd.choice([SATURDAY, SUNDAY]), [10, 15, 19])}))
    for _ in range(COUNTS["step_free_arrive_by"]):
        ask = pair(accessible=True)
        out_of_order = frozenset(rnd.sample(accessible, 10)) - set(ask.values())
        out.append(Case("step_free_arrive_by", {**ask, "step_free": True, "arrive_by": at(WEDNESDAY, [9, 18])}, out_of_order))
    for _ in range(COUNTS["step_free_disrupted"]):
        ask = pair(accessible=True)
        out_of_order = frozenset(rnd.sample(accessible, 10)) - set(ask.values())
        a, late = rnd.sample(SUSPENDABLE, 2)
        out.append(Case("step_free_disrupted", {**ask, "step_free": True, "depart": at(WEDNESDAY, [9, 17]),
                                                "problems": {a: "Suspended", late: "Delays"}}, out_of_order))
    for _ in range(COUNTS["short_walk"]):
        ends = pair()
        out.append(Case("short_walk", {"location": point(ends["start"]), "goal_point": point(ends["goal"]),
                                       "max_walk_m": SHORT_WALK_M, "depart": at(WEDNESDAY, [8, 13, 18])}))
    for _ in range(COUNTS["excluded_line"]):
        ends = pair()
        at_ends = {line for s in _complex_of(ends["start"]) | _complex_of(ends["goal"]) for line in tr.station(s)["lines"]}
        out.append(Case("excluded_line", {**ends, "exclude": rnd.sample([r for r in SUSPENDABLE if r not in at_ends], 2),
                                          "depart": at(WEDNESDAY, [8, 13, 18])}))
    for _ in range(COUNTS["preferred_line"]):
        out.append(Case("preferred_line", {**pair(), "prefer": rnd.choice(SUSPENDABLE), "depart": at(WEDNESDAY, [8, 13, 18])}))
    complexes = defaultdict(set)
    for sid, cid in tr.load_exits()["complexes"].items():
        complexes[cid].add(sid)
    served = {s for v in patterns.values() for stops in v for s in stops}
    hubs = sorted(s for group in complexes.values() if len(group) >= BIG_COMPLEX_STATIONS for s in group if s in served)
    for _ in range(COUNTS["big_complex"] if hubs else 0):
        ends, hub = pair(), rnd.choice(hubs)
        side = rnd.choice(["start", "goal"])
        other = ends["goal" if side == "start" else "start"]
        if tr.same_complex(hub, other):
            continue
        out.append(Case("big_complex", {**{side: hub, ("goal" if side == "start" else "start"): other},
                                        "depart": at(rnd.choice([WEDNESDAY, SATURDAY]), [8, 12, 18, 22])}))
    for _ in range(COUNTS["address_overnight"]):
        ends = pair()
        out.append(Case("address_overnight", {"location": point(ends["start"]), "goal_point": point(ends["goal"]),
                                              "depart": at(WEDNESDAY, [0, 1, 2, 3])}))
    for _ in range(COUNTS["planned_work_night"]):
        line = rnd.choice(sorted(patterns))
        stops = rnd.choice(patterns[line])
        size = rnd.randint(*PLANNED_WORK_STATIONS)
        first = rnd.randrange(1, len(stops) - size)
        closed = frozenset(stops[first:first + size])
        ends = {"start": rnd.choice(stops[:first]), "goal": rnd.choice(stops[first + size:])}
        if ends["start"] in closed or ends["goal"] in closed or tr.same_complex(ends["start"], ends["goal"]):
            ends = pair()
        out.append(Case("planned_work_night", {**ends, "depart": at(rnd.choice([WEDNESDAY, SATURDAY]), [0, 1, 23]),
                                               "suspensions": {"segments": {line: closed}}}))
    for _ in range(COUNTS["railroad_weekend"]):
        out.append(Case("railroad_weekend", {**pair(), "modes": ["subway", tr.LIRR],
                                             "depart": at(rnd.choice([SATURDAY, SUNDAY]), [9, 14, 19])}))
    for _ in range(COUNTS["disrupted_weekend"]):
        a, b, late = rnd.sample(SUSPENDABLE, 3)
        out.append(Case("disrupted_weekend", {**pair(), "depart": at(rnd.choice([SATURDAY, SUNDAY]), [10, 16, 21]),
                                              "problems": {a: "Suspended", b: "Suspended", late: "Delays"}}))
    return out


def problems_with(case, answer):
    """What's wrong with a planner answer: a sorted list of short descriptions, [] when it's fine."""
    if not answer["options"]:
        return ["no options"]
    ask, found = case.ask, set()
    deadline = ask["arrive_by"].timestamp() if "arrive_by" in ask else None
    leave_from = ask["depart"].timestamp() if "depart" in ask else None
    overnight = (ask.get("depart") or ask["arrive_by"]).hour < 6 or (ask.get("depart") or ask["arrive_by"]).hour == 23
    suspended = {r for r, s in ask.get("problems", {}).items() if s in tr.CLOSED_STATUSES}
    uses_suspended = lambda o: any(leg.get("route") in suspended for leg in o["legs"])
    segments = (ask.get("suspensions") or {}).get("segments") or {}
    shuttles = (ask.get("suspensions") or {}).get("shuttles") or {}
    excluded = set(ask.get("exclude") or ())

    def through_closed(o):  # rides a line where it isn't running (CL-28)
        for leg in o["legs"]:
            # a replacement shuttle bus (CL-38) runs where the line doesn't
            shut = segments.get(leg.get("route")) if leg["kind"] == "ride" and leg.get("mode") != "shuttle" else None
            if shut and ({leg["from"].get("id"), leg["to"].get("id")} | {s.get("id") for s in leg.get("stops", [])}) & shut:
                return True
        return False
    for o in answer["options"]:
        rides = [leg for leg in o["legs"] if leg["kind"] == "ride"]
        if not rides:
            found.add("no ride")
            continue
        if deadline and o["arrive_at"] > deadline:
            found.add("arrives after the deadline")
        if deadline and not overnight and deadline - o["arrive_at"] > MAX_EARLY_SECONDS:
            found.add("arrives over an hour early")
        if leave_from and o["leave_at"] < leave_from - 60:
            found.add("leaves before the rider can")
        visited = []
        for leg in rides:
            if leg["arrive"] <= leg["depart"]:
                found.add("a ride takes no time")
            times = [s["time"] for s in leg["stops"] if "time" in s]
            if times != sorted(times):
                found.add("stops out of order")
            visited += [s["id"] for s in leg["stops"][:-1] if s.get("id")]
        if len(visited) != len(set(visited)) and not ({rides[0]["from"].get("id"), rides[-1]["to"].get("id")} & _one_way_stations()):
            found.add("rides through a station twice")
        for before, after in zip(rides, rides[1:]):
            gap = after["depart"] - before["arrive"]
            if gap < MIN_CHANGE_SECONDS:
                found.add("change under a minute")
            here = before["to"].get("id")
            if here and here == after["from"].get("id") and gap < tr.change_seconds(here, before["direction"] == after["direction"]):
                found.add("change faster than the MTA allows for")
            elif here and after["from"].get("id") and tr.same_complex(here, after["from"]["id"]) and \
                    gap < tr.passage_minutes(here, after["from"]["id"], 0) * 60:
                found.add("change faster than the MTA allows for")
            if gap > MAX_WAIT_SECONDS and not overnight:
                found.add("waits over 45 minutes for a change")
        if uses_suspended(o) and not (o["disrupted"] and all(uses_suspended(x) for x in answer["options"])):
            found.add("uses a suspended line though another way exists")
        for leg in rides:
            if leg.get("mode") == "shuttle":  # CL-38: only where the alert says the buses run, across the work
                if leg["route"] not in shuttles:
                    found.add("a shuttle bus where none runs")
                elif not ({s.get("id") for s in leg.get("stops", [])} & shuttles[leg["route"]]):
                    found.add("a shuttle bus away from the closed stretch")
        if through_closed(o) and not all(through_closed(x) for x in answer["options"]):
            found.add("rides through planned work though another way exists")
        for end, leg, side in (("start", o["legs"][0], "from"), ("goal", o["legs"][-1], "to")):
            sid = (leg.get(side) or {}).get("id")
            if end in ask and not (sid and tr.same_complex(sid, ask[end])):
                found.add(f"doesn't {'start' if end == 'start' else 'end'} where the rider asked")
        if excluded & {leg.get("route") for leg in rides}:
            found.add("uses a line the rider excluded")
        if o["transfers"] != len(rides) - 1:
            found.add("wrong number of changes")
        found |= _timeline_problems(o, rides)
        if abs((o["arrive_at"] - o["leave_at"]) / 60 - o["minutes"]) > ROUNDING_MINUTES:
            found.add("minutes don't add up")
        if ask.get("step_free"):
            touched = {leg[side]["id"] for leg in rides for side in ("from", "to") if leg[side].get("id")}
            bad = {s for s in touched if not tr.is_step_free(s) or s in case.blocked}
            if bad and (o["accessibility"]["status"] == "verified" or "step_free" in o["labels"]):
                found.add("called step-free through a station that isn't")
    same = [tuple((leg["route"], leg["from"].get("id"), leg["to"].get("id")) for leg in o["legs"] if leg["kind"] == "ride") for o in answer["options"]]
    if len(set(same)) != len(same):
        found.add("the same trip twice")
    return sorted(found)


def _joins(a, b):
    """Does a walk or ride that ends at `a` meet the next one starting at `b`? A missing end can't be checked."""
    if not a or not b:
        return True
    if a.get("id") and b.get("id"):
        return a["id"] == b["id"] or tr.same_complex(a["id"], b["id"])
    return a.get("name") == b.get("name")


def _timeline_problems(o, rides):
    """CL-59: the legs of a trip join up, and its times add up from them (BUG-83: the final walk left out
    the walk from the station to a bus stop near the place, so the trip arrived minutes after its legs did)."""
    found = set()
    legs = o["legs"]
    moves = [leg for leg in legs if leg["kind"] in ("walk", "ride")]
    if any(not _joins(x.get("to"), y.get("from")) for x, y in zip(moves, moves[1:])):
        found.add("legs don't join")
    for leg in rides:
        times = [s["time"] for s in leg["stops"] if "time" in s]
        if times and (times[0] != leg["depart"] or times[-1] != leg["arrive"]):
            found.add("a ride's times don't match its stops")
    last = legs.index(rides[-1])
    after = sum(leg.get("minutes", 0) for leg in legs[last + 1:] if leg["kind"] == "walk") * 60
    if abs(rides[-1]["arrive"] + after - o["arrive_at"]) > TIMELINE_SLACK_SECONDS:
        found.add("the arrival doesn't follow from the last ride and walk")
    for before, after_ride in zip(rides, rides[1:]):
        between = legs[legs.index(before) + 1:legs.index(after_ride)]
        walked = sum(leg.get("minutes", 0) for leg in between if leg["kind"] == "walk") * 60
        if before["arrive"] + walked > after_ride["depart"] + TIMELINE_SLACK_SECONDS:
            found.add("a walk between rides takes longer than the time for it")
    return found


def _no_trip_expected(case, table):
    """No timed trip is the right answer when a station at either end has no trains that day (Wall St's 2/3
    on 2017 weekends) or the two places are within a walk (CL-34). The app then answers with typical times."""
    ask = case.ask
    when = ask.get("depart") or ask.get("arrive_by")
    day = timetable.service_day(when)[0]
    for sid in (ask.get("start"), ask.get("goal")):
        if sid and not any(sid in p["stops"] and any(table.runs(svc, day) for svc in p["trips"]) for p in table.patterns):
            return True
    a = ask.get("location") or (ask.get("start") and _where(ask["start"]))
    b = ask.get("goal_point") or (ask.get("goal") and _where(ask["goal"]))
    return bool(a and b and distance_km(a, b) * 1000 <= WALKABLE_M)


def no_station_on_foot(case):
    """An end of the trip from which no station can be walked to without crossing open water (A2-19): a point the
    random spread put in the Arthur Kill or on a Jamaica Bay marsh. "No route" is the right answer there."""
    stations = [(s["lat"], s["lon"]) for s in tr._stations().values() if "lat" in s]
    return any(p and not any(landmass.walkable(p, q) for q in stations)
               for p in (case.ask.get("location"), case.ask.get("goal_point")))


def _complex_of(sid):
    """The station and every station joined to it inside the gates (Myrtle-Wyckoff: the M and the L)."""
    complexes = tr.load_exits()["complexes"]
    return {sid} | ({other for other, c in complexes.items() if c == complexes[sid]} if sid in complexes else set())


def _where(sid):
    s = tr.station(sid)
    return (s["lat"], s["lon"])


def _one_way_stations():
    """Stations trains stop at in one direction only (Aqueduct Racetrack: Manhattan-bound only). Getting
    there, or away, can mean riding one stop past and coming back, which isn't backtracking (CL-34)."""
    table = timetable.current()
    if table is None:
        return frozenset()
    key = id(table)
    if _ONE_WAY.get("key") != key:
        directions = defaultdict(set)
        for p in table.patterns:
            for sid in p["stops"]:
                directions[sid].add(p["dir"])
        _ONE_WAY.update(key=key, stations=frozenset(sid for sid, d in directions.items() if len(d) == 1))
    return _ONE_WAY["stations"]


_ONE_WAY = {}


def _planned_work_avoidable(case, answer):
    """Every option rides through the closed stretch: right only if there's no way at all without that line."""
    segments = (case.ask.get("suspensions") or {}).get("segments") or {}
    if not segments or not answer["options"]:
        return []
    shut = lambda leg: segments.get(leg.get("route")) or frozenset()
    touches = lambda leg: leg["kind"] == "ride" and leg.get("mode") != "shuttle" and bool(
        ({leg["from"].get("id"), leg["to"].get("id")} | {s.get("id") for s in leg.get("stops", [])}) & shut(leg))
    if not all(any(touches(leg) for leg in o["legs"]) for o in answer["options"]):
        return []  # problems_with judges the mixed case
    without = planner.plan_timed(live=False, **{**case.ask, "exclude": [*case.ask.get("exclude", ()), *segments]})
    return ["rides through planned work though another way exists"] if without and without["options"] else []


def run(every=1, table=None, progress=None):
    """Plan every `every`th journey. Returns (number checked, [(case, problems)], [refused cases]).

    Refused = no answer to a step-free trip. That's right when the elevator that's out is on the only
    way there (St George, say), so it's reported but isn't wrong. So is no answer when an end has no trains
    that day or the two places are a walk apart (_no_trip_expected), and no option when an end can't walk to
    any station without crossing open water (no_station_on_foot). Any other trip must get an answer."""
    table = table or load_timetable()
    chosen = cases(table)[::every]
    wrong, refused = [], []
    with mock.patch("myapp.timetable.current", return_value=table):
        for n, case in enumerate(chosen, 1):
            with mock.patch("myapp.planner._blocked_stations", return_value=(set(case.blocked), True)):
                answer = planner.plan_timed(live=False, **case.ask)
            if answer is None and (case.kind.startswith("step_free") or _no_trip_expected(case, table)):
                refused.append(case)
            elif answer is not None and not answer["options"] and no_station_on_foot(case):
                refused.append(case)
            elif answer is None:
                wrong.append((case, ["no answer"]))
            elif found := problems_with(case, answer) or _planned_work_avoidable(case, answer):
                wrong.append((case, found))
            if progress:
                progress(n, len(chosen))
    return len(chosen), wrong, refused


def _second_batch(rnd, pair, at, point, accessible, patterns, boroughs, names):
    """CL-34, second batch: every pair of boroughs, the airports, and more of every everyday kind."""
    out = []
    for a in names:
        for b in names:
            for _ in range(BOROUGH_PAIR_EACH):
                start, goal = rnd.choice(boroughs[a]), rnd.choice(boroughs[b])
                if tr.same_complex(start, goal):
                    continue
                day = rnd.choice([WEDNESDAY, WEDNESDAY, SATURDAY, SUNDAY])
                out.append(Case("borough_pair", {"start": start, "goal": goal, "depart": at(day, [7, 10, 13, 16, 19, 22])}))

    def near(spot):
        return (round(spot[0] + rnd.uniform(-AIRPORT_SPREAD[0], AIRPORT_SPREAD[0]), 5),
                round(spot[1] + rnd.uniform(-AIRPORT_SPREAD[1], AIRPORT_SPREAD[1]), 5))
    for _ in range(COUNTS["airport_jfk_to"]):
        out.append(Case("airport_jfk_to", {"start": pair()["start"], "goal_point": near(JFK_TERMINALS),
                                           "depart": at(rnd.choice([WEDNESDAY, SATURDAY]), [5, 9, 14, 19, 23])}))
    for _ in range(COUNTS["airport_jfk_from"]):
        out.append(Case("airport_jfk_from", {"location": near(JFK_TERMINALS), "goal": pair()["goal"],
                                             "depart": at(rnd.choice([WEDNESDAY, SUNDAY]), [6, 11, 16, 21])}))
    for _ in range(COUNTS["airport_lga"]):
        ends = pair()
        ask = {"start": ends["start"], "goal_point": near(LGA_TERMINALS)} if rnd.random() < .5 else \
            {"location": near(LGA_TERMINALS), "goal": ends["goal"]}
        out.append(Case("airport_lga", {**ask, "depart": at(WEDNESDAY, [7, 12, 17, 21])}))
    for _ in range(COUNTS["depart_more"]):
        out.append(Case("depart_more", {**pair(), "depart": at(rnd.choice([WEDNESDAY, SATURDAY, SUNDAY]), list(range(5, 23)))}))
    for _ in range(COUNTS["arrive_by_more"]):
        out.append(Case("arrive_by_more", {**pair(), "arrive_by": at(rnd.choice([WEDNESDAY, SATURDAY]), list(range(6, 24)))}))
    for _ in range(COUNTS["step_free_more"]):
        ask = pair(accessible=True)
        out_of_order = frozenset(rnd.sample(accessible, 10)) - set(ask.values())
        out.append(Case("step_free_more", {**ask, "step_free": True,
                                           "depart": at(rnd.choice([WEDNESDAY, SUNDAY]), [7, 12, 15, 20])}, out_of_order))
    for _ in range(COUNTS["overnight_more"]):
        late = at(rnd.choice([WEDNESDAY, SATURDAY, SUNDAY]), [0, 1, 2, 3, 4, 5])
        out.append(Case("overnight_more", {**pair(), "depart": late}))
    for _ in range(COUNTS["disrupted_more"]):
        a, late = rnd.sample(SUSPENDABLE, 2)
        out.append(Case("disrupted_more", {**pair(), "depart": at(WEDNESDAY, [7, 12, 18, 22]),
                                           "problems": {a: rnd.choice(["Suspended", "Part Suspended"]), late: "Delays"}}))
    for _ in range(COUNTS["planned_work_more"]):
        line = rnd.choice(sorted(patterns))
        stops = rnd.choice(patterns[line])
        size = rnd.randint(*PLANNED_WORK_STATIONS)
        first = rnd.randrange(1, len(stops) - size)
        closed = frozenset(stops[first:first + size])
        ends = pair() if rnd.random() < .5 else {"start": rnd.choice(stops[:first]), "goal": rnd.choice(stops[first + size:])}
        if ends["start"] in closed or ends["goal"] in closed or tr.same_complex(ends["start"], ends["goal"]):
            ends = pair()
        out.append(Case("planned_work_more", {**ends, "depart": at(rnd.choice([SATURDAY, SUNDAY]), [7, 11, 15, 19, 23]),
                                              "suspensions": {"segments": {line: closed}}}))
    for _ in range(COUNTS["address_more"]):
        ends = pair()
        out.append(Case("address_more", {"location": point(ends["start"]), "goal_point": point(ends["goal"]),
                                         "depart": at(rnd.choice([WEDNESDAY, SATURDAY]), [7, 11, 15, 19, 22])}))
    for _ in range(COUNTS["delayed_only"]):
        delayed = rnd.sample(SUSPENDABLE, 2)
        out.append(Case("delayed_only", {**pair(), "depart": at(WEDNESDAY, [8, 17]),
                                         "problems": {r: "Delays" for r in delayed}}))
    return out
