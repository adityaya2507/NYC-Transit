"""Time-aware trip planning over the real timetable (RAPTOR).

RAPTOR works in rounds: round 1 finds everywhere you can reach with one train, round 2
with one change, and so on. Each round scans every train pattern that stops somewhere
reached in the round before, hops on the earliest train you could actually catch, and
rides it along. That gives, for each number of changes, the earliest you can arrive,
which is exactly the trade-off riders care about ("fastest" vs "fewest changes").

Waiting is real here: a train that left a minute before you got to the platform is
gone, the 5 runs local at night, the B doesn't run on weekends. Trains in the live
feeds replace their scheduled versions, so delays and cancellations count too.
"""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field

INF = float("inf")
MAX_ROUNDS = 5  # four changes is plenty for anywhere in the city
CHANGE_SECONDS = 120  # getting from one train to another in the same station, unless Options says otherwise
STREET_WALK_TOLL_SECONDS = 1200  # walking out of the system mid-trip means paying again
BUS_WALK = "bus"  # the `inside` of a walk to or from a bus stop (planner._bus_extras): no toll, bus transfers are free
# "Leave later" (_leave_late) keeps this much more than the change time or walk on a connection it moves, so a
# train a minute or two late still makes it (CL-37). Never a reason to take a train earlier than RAPTOR's.
LEAVE_LATE_SPARE_SECONDS = 120
# CL-86: modes where a later train of another line between the same two stations is the same trip, later (the 2 for
# the 5 from Intervale Av to 149 St). One fare and one platform-to-platform change on the subway; not buses, whose
# routes can be express fares, nor the railroads' own tickets.
OTHER_LINE_LEAVE_LATE_MODES = ("subway",)


@dataclass
class Route:
    """One stop pattern with its trains (start times in seconds since the query day's midnight)."""
    route: str
    direction: str
    stops: list
    offsets: list
    starts: list
    headsign: str = ""
    live: bool = False
    index: dict = field(default_factory=dict)
    mode: str = "subway"  # or "bus"
    no_pickup: frozenset = frozenset()  # stop positions where it can't be boarded (express buses; GTFS pickup_type)
    no_dropoff: frozenset = frozenset()  # and where it doesn't let riders off (drop_off_type)
    # No fare to board it (the Staten Island Ferry): walking out of the system to it isn't paying again, so a
    # street walk to one of its stops is not charged STREET_WALK_TOLL_SECONDS for boarding it (BUG-99, CL-75).
    free: bool = False
    # Whether its trains' times never step back along the stops (every timetable pattern; a live feed may not). Then a
    # train that reaches a stop no earlier than the trip already found to the goal reaches every later stop no
    # earlier either, so the search leaves it there (CL-91). None: not worked out yet (`_steady`, the first time the
    # search scans it, so routes built for a request and never scanned cost nothing).
    steady: bool = field(default=None, repr=False, compare=False)

    def __post_init__(self):
        if not self.index:
            self.index = {sid: i for i, sid in enumerate(self.stops)}


@dataclass
class Options:
    allowed: object = None  # route -> bool
    boardable: object = None  # station -> bool (step-free: elevators working)
    street_walks: bool = True  # False: one fare, no walk out of the system (except to board a free route, CL-75)
    max_rounds: int = MAX_ROUNDS
    change: object = None  # (station, same direction?) -> seconds needed to change trains there
    passage_extra: int = 0  # seconds added to every walk between platforms or stations (elevators)
    # {route: stations} where that line isn't running (planned work, CL-28): no boarding, getting off or riding
    # through them. Only scheduled patterns: a live train is a real train, so the feed's own stops count.
    closed_stops: dict = None
    # Whether a street walk from a station can end the trip at a goal (to a station: yes). To a place, the goal
    # stations and stops each carry the walk from them, so walking to one stop to walk on from it is one walk
    # from the station, and only its last part would be counted and shown (BUG-83, CL-59).
    goal_by_street_walk: bool = True
    # (station, station) -> whether a street walk between them is no second fare (the MTA's free out-of-system
    # transfers, planner's `_free_street_walk`). Only used to tell which trips pay twice (CL-95, `_pays_twice`).
    free_street_walk: object = None


def build_routes(timetable, day, live_trips=(), live_until=None, cancelled=None):
    """Routes for one service day: the scheduled patterns plus any live trains.

    `live_trips`: [{"route", "dir", "stops": [station], "times": [seconds since midnight], "headsign"}].
    `live_until`: {(route, dir): seconds}: scheduled trains that start before this are
    covered by the live feed (or cancelled), so they're dropped.
    `cancelled`: {(route, dir): {start seconds}}: scheduled trains the live feed says won't run.
    """
    live_until, cancelled = live_until or {}, cancelled or {}
    routes = []
    for pattern, starts in zip(timetable.patterns, timetable.starts_for(day)):
        cutoff = live_until.get((pattern["route"], pattern["dir"]))
        if cutoff is not None:
            starts = starts[bisect_left(starts, cutoff):]
        gone = cancelled.get((pattern["route"], pattern["dir"]))
        if gone:
            starts = [s for s in starts if s not in gone]
        if starts:
            routes.append(Route(pattern["route"], pattern["dir"], pattern["stops"], pattern["offsets"], starts,
                                pattern.get("headsign", ""), index=pattern["index"]))
    for trip in live_trips:
        if len(trip["stops"]) >= 2:
            first = trip["times"][0]
            routes.append(Route(trip["route"], trip["dir"], trip["stops"], [t - first for t in trip["times"]], [first],
                                trip.get("headsign", ""), live=True))
    return routes


def index_routes(routes):
    """{station: [(route index, stop index)]}"""
    serving = {}
    for ri, r in enumerate(routes):
        for i, sid in enumerate(r.stops):
            serving.setdefault(sid, []).append((ri, i))
    return serving


def raptor(routes, serving, walks, starts, goals, depart, options=None):
    """Earliest arrivals by number of rides.

    starts: [(station, seconds on foot to reach it)]; goals: {station: seconds on foot after it};
    walks: {station: [(other, minutes, inside)]}; depart: seconds since midnight.
    Returns [journey, ...] (fewest rides first), each strictly earlier than the one before.
    A journey is {"arrive", "rides", "parts": [("walk", from, to, dep, arr, inside) | ("ride", Route, trip, i, j)]}.
    """
    options = options or Options()
    allowed = options.allowed or (lambda route: True)
    boardable = options.boardable or (lambda station: True)
    # The scan below visits about a million stops per trip, so it asks the filter once per stop, and not at all when
    # there's none (CL-88: about 7% of the median planning time went on these calls).
    stop_filter = options.boardable
    change = options.change or (lambda station, same_direction: CHANGE_SECONDS)
    # The search asks for the same change times over and over (1.7 million calls for one arrive-by trip from
    # Pelham Bay Park to South Ferry, ~1,200 distinct answers), so remember them for this search (A2-16).
    change_memo = {}
    allowed_memo = {}  # route name -> allowed: asked once per search, not once per route pattern per round
    closed_stops = options.closed_stops or {}
    labels = [{}]  # per round: station -> (time, parent)
    best = {}
    for sid, secs in starts:
        t = depart + secs
        if t < best.get(sid, INF):
            best[sid] = t
            labels[0][sid] = (t, ("start", secs))
    marked = set(labels[0])
    journeys = []
    best_goal = INF
    # Street walks to a stop where a free route boards (BUG-99, CL-75). The toll keeps the search from taking a walk
    # out of the system that costs a second fare, but boarding the Staten Island Ferry costs nothing: from Bowling
    # Green (4/5) to the boat is one fare. Whitehall's stop also serves the 1 (`ferry.WHITEHALL`), where a walk in
    # does mean paying again, so the walk can't simply go untolled. Its untolled arrival is kept apart, per round, in
    # `free_labels`, and only free routes board from it; `best` and the ordinary labels keep the toll as before.
    free_stops = {sid for r in routes if r.free for sid in r.stops}
    free_labels = [{}]
    free_best = {}
    # Labels per fare state (CL-95, BUG-112 part 1). `best` adds STREET_WALK_TOLL_SECONDS to a street walk between
    # rides, so a slower arrival that pays no second fare keeps the station; but one label per station then drops the
    # street walk for good, even when the trip it leads to is the quickest (A > F > Q23: the untolled M5 bus walk took
    # 57 St from the A's street walk, though the walk gets there 9 minutes sooner). Such a walk is kept in `paid_labels`
    # ("paid again"), when it gets there strictly sooner than every label the station has. Its trains ride on in that
    # state: their arrivals are kept there too, never in `best` or the ordinary labels, so they take no station from a
    # one-fare trip (what went wrong in CL-94's first try). A paid trip ends a round's answer only when it reaches the
    # goal strictly sooner. `plain_best`: the earliest real arrival (no toll added) of the ordinary labels of earlier
    # rounds; `plain` adds this round's, which a later walk can still replace (a street walk's label, replaced by a
    # slower walk that pays no toll, is the case this is for: it moves to the paid labels).
    paid_search = options.street_walks
    paid_labels = [{}]
    paid_best = {}
    plain_best = {}
    if paid_search:
        for sid, label in labels[0].items():
            plain_best[sid] = label[0]

    def plain(sid, current):
        label = current.get(sid)
        held = plain_best.get(sid, INF)
        return label[0] if label is not None and label[0] < held else held

    # Without street walks into a goal (options.goal_by_street_walk False), the arrivals that may end the trip are
    # kept apart from the labels transfers use: a quicker walk to a bus stop must not erase the ride to it (Codex
    # on #169). goal_best: the earliest such arrival at each goal over all rounds; goal_labels: this round's.
    by_ride_only = not options.goal_by_street_walk
    goal_best = {}
    # Stations with a passage inside to a goal platform: a ride there that `best` didn't take can still end the trip.
    feeds_goal = set()
    if by_ride_only:
        feeds_goal = {sid for sid, links in walks.items() if any(inside is True and other in goals for other, _, inside in links)}

    def goal_time(label_round):
        found = None
        for sid, walk in goals.items():
            label = label_round.get(sid)
            if label is not None and label[1][0] in ("ride", "walk") and label[0] + walk < (found[0] if found else INF):
                found = (label[0] + walk, sid)
        return found

    def eligible(goal_labels, sid, arrive, label, best_at=goal_best):
        if sid in goals and arrive < best_at.get(sid, INF):
            best_at[sid] = arrive
            goal_labels[sid] = label

    paid_goal_best = {}  # the same for arrivals that paid again (CL-95), kept apart in paid_goal_labels

    for k in range(1, options.max_rounds + 1):
        previous, current = labels[k - 1], {}
        previous_get, best_get = previous.get, best.get
        labels.append(current)
        free_previous, free_current = free_labels[k - 1], {}
        free_labels.append(free_current)
        paid_previous, paid_current = paid_labels[k - 1], {}
        paid_labels.append(paid_current)
        paid_improved = set()
        paid_goal_labels = {}
        queue = {}  # route index -> [first, last] index of its stops marked last round
        for sid in marked:
            for ri, i in serving.get(sid, ()):
                span = queue.get(ri)
                if span is None:
                    queue[ri] = [i, i]
                elif i < span[0]:
                    span[0] = i
                elif i > span[1]:
                    span[1] = i
        improved = set()
        goal_labels = {}
        goal_rides = {}  # rides to a goal, or to a station with a passage to one, that `best` didn't take
        # Routes are scanned, and walks taken, in a fixed order (BUG-104). `marked` and `improved` are sets of
        # station ids, whose order changes with Python's hash seed, and every comparison below is a strict `<`:
        # of two equally quick ways to a station, the first one scanned wins. Without a fixed order, the same
        # request could get different options on different workers or after a restart.
        for ri in sorted(queue):
            first, last = queue[ri]
            r = routes[ri]
            ok = allowed_memo.get(r.route)
            if ok is None:
                ok = allowed_memo[r.route] = bool(allowed(r.route))
            if not ok:
                continue
            trip, board, via = None, None, None  # via: the untolled walk it boarded from, if not previous's label
            # A train boarded from a label that has paid again (CL-95), strictly earlier than the ordinary one; via is
            # that label. Kept beside the ordinary train, which goes on exactly as without it.
            ptrip, pboard, pvia = None, None, None
            starts_, offsets = r.starts, r.offsets
            # Live trains really run where the feed says; shuttle buses (CL-38) run where the trains don't.
            shut = None if r.live or r.mode == "shuttle" else closed_stops.get(r.route)
            stops, no_dropoff, no_pickup, trips = r.stops, r.no_dropoff, r.no_pickup, len(starts_)
            free_walks = free_previous if r.free else None
            steady = r.steady
            if steady is None:
                steady = r.steady = _steady(offsets)
            for i in range(first, len(stops)):
                sid = stops[i]
                # Not on a train yet, and nothing here to board from: this stop can change nothing (CL-88). Most stops
                # the scan visits are like this, so they skip the filter and the label lookups below.
                if trip is None and ptrip is None and sid not in previous and \
                        (free_walks is None or sid not in free_walks) and sid not in paid_previous:
                    if i > last:
                        break  # past the last stop marked last round, not on a train: nothing further can board
                    continue
                if shut and sid in shut:  # the line isn't running here: the ride ends before it, none starts here
                    trip = ptrip = None
                    continue
                usable = stop_filter is None or stop_filter(sid)
                if trip is not None:
                    arrive = starts_[trip] + offsets[i]
                    if arrive >= best_goal:
                        # No earlier than the trip already found: on a steady pattern, so is every stop further on,
                        # and every later train. Leave it (CL-91); an earlier train boarded further on still counts.
                        if steady:
                            trip = None
                    elif i not in no_dropoff and usable:
                        ride = (arrive, ("ride", ri, trip, board, i) + ((via,) if via else ()))
                        if by_ride_only:
                            eligible(goal_labels, sid, arrive, ride)
                        if arrive < best_get(sid, INF):
                            best[sid] = arrive
                            current[sid] = ride
                            improved.add(sid)
                        elif by_ride_only and (goal_labels.get(sid) is ride or sid in feeds_goal) and \
                                arrive < goal_rides.get(sid, (INF,))[0]:
                            goal_rides[sid] = ride
                if ptrip is not None:
                    if trip is not None and trip <= ptrip:
                        ptrip = None  # the ordinary train has caught up with it: the same train, one fare less
                    else:
                        arrive = starts_[ptrip] + offsets[i]
                        if arrive >= best_goal:
                            if steady:
                                ptrip = None
                        elif i not in no_dropoff and usable:
                            ride = (arrive, ("ride", ri, ptrip, pboard, i, pvia))
                            if by_ride_only:
                                eligible(paid_goal_labels, sid, arrive, ride, paid_goal_best)
                            # Kept apart: only where it gets there strictly sooner than any label does.
                            if arrive < plain(sid, current) and arrive < paid_best.get(sid, INF):
                                paid_best[sid] = arrive
                                paid_current[sid] = ride
                                paid_improved.add(sid)
                if usable and i not in no_pickup:
                    # The earliest train this stop's labels can catch: (trip index, untolled walk it boarded from or None).
                    catch = None
                    label = previous_get(sid)
                    if label is not None:
                        came = label[1]
                        if came[0] == "ride":
                            key = (sid, routes[came[1]].direction == r.direction)
                            seconds = change_memo.get(key)
                            if seconds is None:
                                seconds = change_memo[key] = change(*key)
                            ready = label[0] + seconds
                        else:
                            ready = label[0]
                        if trip is None or ready <= starts_[trip] + offsets[i]:
                            catch = (bisect_left(starts_, ready - offsets[i]), None)
                    walked_in = free_walks.get(sid) if free_walks is not None else None
                    if walked_in is not None:
                        # The untolled walk (CL-75) boards only a strictly earlier sailing than the label above can, change
                        # time included (a train that gets in first can still be ready later). On the same sailing the
                        # ordinary label is kept: it carries the toll of any street walk earlier in the trip, which the
                        # untolled time doesn't, so it is the one-fare way to that boat (Codex on #292, case 1058).
                        j = bisect_left(starts_, walked_in[0] - offsets[i])
                        if catch is None or j < catch[0]:
                            catch = (j, walked_in)
                    if catch is not None and catch[0] < trips and (trip is None or catch[0] < trip) and \
                            not (steady and starts_[catch[0]] + offsets[i] >= best_goal):  # too late to help (CL-91)
                        trip, board, via = catch[0], i, catch[1]
                    paid_in = paid_previous.get(sid)
                    if paid_in is not None:
                        # Paid again (CL-95): boards only a train strictly earlier than the ordinary one, change time
                        # included, like the untolled walk above.
                        ready = paid_in[0]
                        if paid_in[1][0] == "ride":
                            key = (sid, routes[paid_in[1][1]].direction == r.direction)
                            seconds = change_memo.get(key)
                            if seconds is None:
                                seconds = change_memo[key] = change(*key)
                            ready += seconds
                        j = bisect_left(starts_, ready - offsets[i])
                        if j < trips and (trip is None or j < trip) and (ptrip is None or j < ptrip) and \
                                not (steady and starts_[j] + offsets[i] >= best_goal):
                            ptrip, pboard, pvia = j, i, paid_in
        # Walk on from wherever a train got us. Walks start from the *train* arrival at each
        # station (a snapshot), never from another walk: walk labels store their time without
        # the street-walk toll while `best` includes it, so chaining walks within a round could
        # make two stations each other's parent and the journey rebuild would loop forever.
        rides_here = {sid: current[sid] for sid in sorted(improved)}
        walked = set()
        froms = [(sid, label, True) for sid, label in rides_here.items()]
        froms += [(sid, label, False) for sid, label in goal_rides.items()]  # these only end trips
        # And from trains that paid again (CL-95): on through the station or to a bus stop, still in that state. Not
        # out along the street: that would be a third fare.
        froms += [(sid, paid_current[sid], "paid") for sid in sorted(paid_improved)]
        for sid, ride_label, onward in froms:
            t = ride_label[0]
            bus_again = None  # whether a bus walk from this ride pays again (asked once, if it walks to a bus stop)
            for other, minutes, inside in walks.get(sid, ()):
                if not inside and not options.street_walks and other not in free_stops:
                    continue
                if not (boardable(sid) and boardable(other)) and options.boardable:
                    continue
                toll = 0 if inside else STREET_WALK_TOLL_SECONDS
                if onward == "paid":
                    if not inside:
                        continue
                    arrive = t + minutes * 60 + options.passage_extra
                    if by_ride_only and inside is True and arrive < best_goal:
                        eligible(paid_goal_labels, other, arrive, (arrive, ("walk", sid, inside, ride_label)), paid_goal_best)
                    if arrive < min(plain(other, current), paid_best.get(other, INF), best_goal):
                        paid_best[other] = arrive
                        paid_current[other] = (arrive, ("walk", sid, inside, ride_label))
                        walked.add(other)
                    continue
                if inside == BUS_WALK and not options.street_walks and other not in free_stops:
                    if bus_again is None:
                        bus_again = _bus_changes(ride_label, labels, k, routes) > 0
                    if bus_again:
                        # A second change to or from a bus (C > M5 > R) pays again: a one-fare search doesn't take it, or
                        # its arrival would take the R's stations from C > E > R, which is one fare (BUG-112). The usual
                        # search still may, untolled: such a trip can be the quickest (D > E > Q45 > Q17 for $6). A walk
                        # to a free route (the Staten Island Ferry) is no change: S51 > SIF > M15 is one fare.
                        continue
                arrive = t + minutes * 60 + options.passage_extra + toll
                if onward and not inside and other in free_stops:  # for boarding a free route only (CL-75)
                    untolled = arrive - STREET_WALK_TOLL_SECONDS
                    # Not compared with `best`: an earlier ordinary arrival there may be a ride that still needs its
                    # change time, so which one boards sooner is decided where the free route is scanned (Codex on #292).
                    if untolled < min(free_best.get(other, INF), best_goal):
                        free_best[other] = untolled
                        free_current[other] = (untolled, ("walk", sid, inside, ride_label))
                        walked.add(other)
                if not inside and not options.street_walks:
                    continue  # a one-fare search walks the street only to board a free route (CL-75)
                if by_ride_only and inside is True and arrive < best_goal:  # a passage inside the station still ends it
                    eligible(goal_labels, other, arrive, (arrive, ("walk", sid, inside, ride_label)))
                if not onward:
                    continue  # transfers go on from the label `best` kept
                if arrive < best.get(other, INF) and arrive < best_goal:
                    best[other] = arrive
                    held = current.get(other)
                    current[other] = (arrive - toll, ("walk", sid, inside, ride_label))
                    walked.add(other)
                    if paid_search and held is not None and held[1][0] == "walk" and held[0] < arrive - toll and \
                            held[0] < min(plain_best.get(other, INF), paid_best.get(other, INF)):
                        # A tolled street walk loses the station to a slower walk with no toll: kept as paid (CL-95).
                        paid_best[other] = held[0]
                        paid_current[other] = held
                elif paid_search and toll and arrive - toll < min(plain(other, current), paid_best.get(other, INF),
                                                                  best_goal):
                    # The toll lost it the station, but it gets there sooner than any label does: kept as paid (CL-95).
                    paid_best[other] = arrive - toll
                    paid_current[other] = (arrive - toll, ("walk", sid, inside, ride_label))
                    walked.add(other)
        marked = improved | walked | paid_improved  # a paid train may be the only one there (Codex on #321)
        if paid_search:
            for sid, label in current.items():
                if label[0] < plain_best.get(sid, INF):
                    plain_best[sid] = label[0]
        ends = goal_labels if by_ride_only else current
        found = goal_time(ends)
        journey = None
        if found and found[0] < best_goal:
            journey = _no_backtracking(_reconstruct(labels, k, found[1], routes, goals[found[1]], ends[found[1]]),
                                       boardable, change, walks, options.passage_extra)
        paid_ends = paid_goal_labels if by_ride_only else paid_current
        paid_found = goal_time(paid_ends) if paid_ends else None
        if paid_found and paid_found[0] < (found[0] if journey else best_goal):
            # Against this round's ordinary answer, or else the last journey found: the one it has to beat
            if journey:
                ref, ref_twice = found[0], _pays_twice(journey["parts"], options.free_street_walk)
            else:
                ref, ref_twice = best_goal, bool(journeys) and _pays_twice(journeys[-1]["parts"], options.free_street_walk)
            if ref_twice or paid_found[0] + STREET_WALK_TOLL_SECONDS < ref:
                found = paid_found
                journey = _no_backtracking(_reconstruct(labels, k, found[1], routes, goals[found[1]],
                                                        paid_ends[found[1]]), boardable, change, walks, options.passage_extra)
        if journey:
            best_goal = found[0]
            journeys.append(_leave_late(journey, change, routes, serving, closed_stops, allowed))
        if not marked:
            break
    return journeys


def _pays_twice(parts, free_street_walk=None):
    """Whether a journey pays a second fare (CL-95): it walks along the street from one subway train to another
    (not one of the MTA's free out-of-system transfers, `free_street_walk`), or changes to or from a bus twice
    (A > M5 > R), which the usual search doesn't toll. A walk to or from a free route (the Staten
    Island Ferry) is no change. Judged on the journey as rebuilt (`_no_backtracking` can turn a street walk back to
    the same train into a change inside the station). A trip that paid again beats such a trip by getting there
    sooner; a one-fare trip only by STREET_WALK_TOLL_SECONDS, the toll `best` charges a street walk at the station
    it walks to."""
    before, street, bus_walks, changes = None, False, False, 0  # before: the last paid ride
    for p in parts:
        if p[0] == "ride":
            if p[1].free:
                continue
            if before is not None and street and before[1].mode == p[1].mode == "subway":
                return True
            if before is not None and bus_walks:
                changes += 1
                if changes > 1:
                    return True
            before, street, bus_walks = p, False, False
        elif p[0] == "walk" and before is not None:
            street = street or (not p[5] and not (free_street_walk and free_street_walk(p[1], p[2])))
            bus_walks = bus_walks or p[5] == BUS_WALK
    return False


def _bus_changes(ride_label, labels, k, routes):
    """The changes to or from a bus made by the end of this ride (in round k, BUG-112): walks via a bus stop between two
    paid rides. One fare covers one; a second (subway > bus > subway, bus > subway > bus) pays again. A free ride (the
    Staten Island Ferry) in between doesn't count as a ride: S51, the ferry and the M15 is one change, and one fare."""
    count, paid_after, bus_walk_since = 0, False, False
    label = ride_label
    for _ in range(MAX_RECONSTRUCT_STEPS):
        parent = label[1]
        if parent[0] == "ride":
            _, ri, _trip, board, _i, *via = parent
            r = routes[ri]
            if not r.free:
                if bus_walk_since and paid_after:
                    count += 1
                paid_after, bus_walk_since = True, False
            k -= 1
            label = via[0] if via else labels[k].get(r.stops[board])
            if label is None:
                break
        elif parent[0] == "walk":
            bus_walk_since = bus_walk_since or parent[2] == BUS_WALK
            label = parent[3]
        else:
            break
    return count


def _steady(offsets):
    """Whether times never step back along a pattern's stops (CL-91)."""
    return all(offsets[n] <= offsets[n + 1] for n in range(len(offsets) - 1))


def _no_backtracking(journey, boardable, change, walks=None, passage_extra=0):
    """Change at the first station both trains share, not one further on: riding past Sutphin Blvd to
    Jamaica Center only to come back through Sutphin on the next train is the same trip, but sillier.

    The same goes across a walk between the two rides (CL-34): the F past Jay St-MetroTech to York St, a
    walk to High St and the A back through Jay St is one change at Jay St, on the same two trains.

    And where the next train stops at a station linked to one the first train passes, by a passage inside
    (CL-85, BUG-109): the 5 past 149 St-Grand Concourse to 138 St and the 4 back through 149 St's other
    level is one change at 149 St, through the passage. Only a passage inside (no second fare), timed as
    the search times it (`walks`, plus `passage_extra` for a step-free trip), and only for the same train."""
    parts = journey["parts"]
    n = 0
    while n < len(parts) - 1:
        gap = 1 if parts[n + 1][0] == "ride" else 2 if (
            n + 2 < len(parts) and parts[n + 1][0] == "walk" and parts[n + 2][0] == "ride") else 0
        if parts[n][0] != "ride" or not gap:
            n += 1
            continue
        _, r1, t1, i1, j1 = parts[n]
        _, r2, t2, i2, j2 = parts[n + gap]
        # Across a walk, the station the first train is left at counts too (BUG-112): the D to 7 Av, a street walk to
        # 50 St and the E back through 7 Av is one change at 7 Av, on the same E, and one fare.
        for x in range(i1 + 1, j1 + (gap == 2)):
            sid = r1.stops[x]
            if not boardable(sid) or x in r1.no_dropoff:
                continue
            off = r1.starts[t1] + r1.offsets[x]
            y = r2.index.get(sid)
            if y is not None and i2 < y < j2 and y not in r2.no_pickup and \
                    off + change(sid, r1.direction == r2.direction) <= r2.starts[t2] + r2.offsets[y]:
                parts[n:n + gap + 1] = [("ride", r1, t1, i1, x), ("ride", r2, t2, y, j2)]
                break
            linked = _passage_change(sid, off, r2, t2, i2, j2, boardable, walks, passage_extra)
            if linked:
                y, other, there = linked
                parts[n:n + gap + 1] = [("ride", r1, t1, i1, x), ("walk", sid, other, off, there, True),
                                        ("ride", r2, t2, y, j2)]
                break
        n += 1
    return journey


def _passage_change(sid, off, r2, t2, i2, j2, boardable, walks, passage_extra):
    """(y, station, arrival) where a passage inside from `sid` (reached at `off`) leads to a station the second
    train stops at after it was boarded (i2 < y < j2), in time for that same train; or None."""
    for other, minutes, inside in (walks or {}).get(sid, ()):
        y = r2.index.get(other)
        if inside is not True or y is None or not i2 < y < j2 or y in r2.no_pickup or not boardable(other):
            continue
        there = off + minutes * 60 + passage_extra
        if there <= r2.starts[t2] + r2.offsets[y]:
            return y, other, there
    return None


def _leave_late(journey, change, routes=(), serving=None, closed_stops=None, allowed=None):
    """Take the latest earlier trains that still make each connection, so no one is told to leave now and
    wait hours on a platform (CL-34: a step-free trip from 51 St waited 230 min at Fulton St for the one A
    that runs to Rockaway Park). Any pattern of the same line between the same two stations will do (a
    line's later trains are often another pattern). The last train, and so the arrival, never changes.
    A moved train keeps LEAVE_LATE_SPARE_SECONDS on top of the change time or walk (CL-37).

    CL-86: given `allowed` (the search's route filter), a later subway train of another line between the same two
    stations will do too (the 2 at 05:23:30 from Intervale Av to 149 St, for the 4 that the 5 at 05:20 makes), when
    the rider may take that line and it is as live as the train it replaces (a timetable 2 doesn't stand in for a
    live 5). Without `allowed`, only the same line, as before."""
    parts = journey["parts"]
    closed_stops = closed_stops or {}
    rides = [n for n, p in enumerate(parts) if p[0] == "ride"]
    for a in range(len(rides) - 2, -1, -1):
        n, m = rides[a], rides[a + 1]
        between = parts[n + 1:m]
        if any(p[0] != "walk" for p in between):
            continue
        _, r, trip, i, j = parts[n]
        _, r2, trip2, i2, _ = parts[m]
        board_next = r2.starts[trip2] + r2.offsets[i2]
        walked = sum(p[4] - p[3] for p in between)
        board_sid, off_sid = r.stops[i], r.stops[j]
        best = (r.starts[trip] + r.offsets[i], r, trip, i, j)
        candidates = [(r, i)] + [(routes[ri], x) for ri, x in (serving or {}).get(board_sid, ()) if routes[ri] is not r]
        came_by = _arriving_ride(parts, rides, a)
        for cand, x in candidates:
            y = cand.index.get(off_sid)
            if cand.mode != r.mode or y is None or y <= x or x in cand.no_pickup or y in cand.no_dropoff:
                continue
            if cand.route != r.route and not _other_line_will_do(cand, r, allowed):
                continue
            shut = None if cand.live or cand.mode == "shuttle" else closed_stops.get(cand.route)
            if shut and any(sid in shut for sid in cand.stops[x:y + 1]):
                continue
            need = (walked if between else change(off_sid, cand.direction == r2.direction)) + LEAVE_LATE_SPARE_SECONDS
            latest = bisect_right(cand.starts, board_next - need - cand.offsets[y]) - 1
            if latest < 0 or cand.starts[latest] + cand.offsets[x] <= best[0]:
                continue
            if came_by is not None and not _in_time_for(came_by, cand, latest, x, change):
                continue  # Codex on #308: the train before this one must still make the change onto it
            best = (cand.starts[latest] + cand.offsets[x], cand, latest, x, y)
        departs, r_new, trip_new, i_new, j_new = best
        if r_new is r and trip_new == trip:
            continue
        shift = departs - (r.starts[trip] + r.offsets[i])
        parts[n] = ("ride", r_new, trip_new, i_new, j_new)
        t = r_new.starts[trip_new] + r_new.offsets[j_new]
        for k in range(n + 1, m):  # the walks after it set off when it arrives
            _, a_sid, b_sid, dep, arr, inside = parts[k]
            parts[k] = ("walk", a_sid, b_sid, t, t + arr - dep, inside)
            t += arr - dep
        if a == 0:  # and so does everything before the first train
            for k in range(n):
                p = parts[k]
                if p[0] == "start":
                    parts[k] = (p[0], p[1], p[2], p[3] + shift)
                elif p[0] == "walk":
                    parts[k] = ("walk", p[1], p[2], p[3] + shift, p[4] + shift, p[5])
    return journey


def _arriving_ride(parts, rides, a):
    """The ride that the a-th ride is changed onto from directly (no walk between), or None: the first ride, or one
    reached on foot, has no change time to keep."""
    if a == 0 or rides[a] != rides[a - 1] + 1:
        return None
    return parts[rides[a - 1]]


def _in_time_for(came_by, cand, trip, x, change):
    """Can a rider off `came_by` change at its last stop onto `cand`'s `trip` boarding at position x? The change time
    depends on the two trains' directions, so a train of another line (CL-86) may need longer than the one it
    replaces: a cross-platform change going the same way, the full change going the other way."""
    _, r0, t0, _, j0 = came_by
    sid = r0.stops[j0]
    return r0.starts[t0] + r0.offsets[j0] + change(sid, r0.direction == cand.direction) <= cand.starts[trip] + cand.offsets[x]


def _other_line_will_do(cand, r, allowed):
    """CL-86: may `_leave_late` swap the train on line `r` for one on line `cand` between the same two stations?"""
    return allowed is not None and r.mode in OTHER_LINE_LEAVE_LATE_MODES and cand.live == r.live and allowed(cand.route)


def leave_by(journey, target, change, routes=(), serving=None, closed_stops=None):
    """BUG-107 (CL-81), for a deadline: the same trip on the latest trains that still get there by `target`.

    An arrive-by search runs from one departure and finds the earliest arrival after it, so a trip it finds can set
    off well before it needs to (the Q from 34 St-Herald Sq at 17:05 to be at Parkside Av by 17:45, though the 17:11
    makes it). The last train moves to the latest of its line between the same two stations that, with the walks
    after it, still arrives by `target`; then every earlier train to the latest that makes its connection
    (`_leave_late`). Same lines, stops and walks; only the times move. Only when the first train leaves later: a
    later last train with the same start would just be a longer wait on the way. Returns a new journey (the one given, found
    by a search that may be reused, is left as it was); a late trip, or one already as late as it can be, comes
    back unchanged."""
    if journey["arrive"] > target:
        return journey
    parts = list(journey["parts"])
    rides = [n for n, p in enumerate(parts) if p[0] == "ride"]
    if not rides or any(p[0] != "walk" for p in parts[rides[-1] + 1:]):
        return journey
    closed_stops = closed_stops or {}
    m = rides[-1]
    _, r, trip, i, j = parts[m]
    after = parts[m + 1:]
    tail = sum(p[4] - p[3] for p in after) + journey["final_walk"]
    board_sid, off_sid = r.stops[i], r.stops[j]
    best = (r.starts[trip] + r.offsets[i], r, trip, i, j)
    candidates = [(r, i)] + [(routes[ri], x) for ri, x in (serving or {}).get(board_sid, ()) if routes[ri] is not r]
    for cand, x in candidates:
        y = cand.index.get(off_sid)
        if cand.route != r.route or cand.mode != r.mode or y is None or y <= x or x in cand.no_pickup or y in cand.no_dropoff:
            continue
        shut = None if cand.live or cand.mode == "shuttle" else closed_stops.get(cand.route)
        if shut and any(sid in shut for sid in cand.stops[x:y + 1]):
            continue
        latest = bisect_right(cand.starts, target - tail - cand.offsets[y]) - 1
        if latest >= 0 and cand.starts[latest] + cand.offsets[x] > best[0]:
            best = (cand.starts[latest] + cand.offsets[x], cand, latest, x, y)
    departs, r_new, trip_new, i_new, j_new = best
    if r_new is r and trip_new == trip:
        return journey
    shift = departs - (r.starts[trip] + r.offsets[i])
    parts[m] = ("ride", r_new, trip_new, i_new, j_new)
    t = r_new.starts[trip_new] + r_new.offsets[j_new]
    for k in range(m + 1, len(parts)):  # the walks after it set off when it arrives
        _, a_sid, b_sid, dep, arr, inside = parts[k]
        parts[k] = ("walk", a_sid, b_sid, t, t + arr - dep, inside)
        t += arr - dep
    if len(rides) == 1:  # a one-train trip: everything before it moves with it
        for k in range(m):
            p = parts[k]
            if p[0] == "start":
                parts[k] = (p[0], p[1], p[2], p[3] + shift)
            elif p[0] == "walk":
                parts[k] = ("walk", p[1], p[2], p[3] + shift, p[4] + shift, p[5])
    moved = _leave_late(dict(journey, parts=parts), change, routes, serving, closed_stops)
    moved["arrive"] = _arrival(moved["parts"]) + moved["final_walk"]
    if _first_departure(moved) <= _first_departure(journey):
        return journey  # no later start, so a later last train only adds a wait (Codex on #295: 20 min at x)
    return moved


def _first_departure(journey):
    """When a journey's first train leaves (seconds of the day)."""
    _, r, trip, i, _ = next(p for p in journey["parts"] if p[0] == "ride")
    return r.starts[trip] + r.offsets[i]


MAX_RECONSTRUCT_STEPS = 64  # a journey has at most MAX_ROUNDS rides and a walk before each


def _reconstruct(labels, k, goal, routes, final_walk, label=None):
    """label: the goal's label in round k, if not labels[k][goal] (a goal arrival kept apart, see raptor)."""
    parts = []
    sid = goal
    label = label or labels[k][sid]
    for _ in range(MAX_RECONSTRUCT_STEPS):
        t, parent = label
        kind = parent[0]
        if kind == "ride":
            _, ri, trip, i, j, *via = parent
            r = routes[ri]
            parts.append(("ride", r, trip, i, j))
            sid = r.stops[i]
            k -= 1
            # the boarding label lives in round k (after decrement), unless it boarded from an untolled walk (CL-75)
            label = via[0] if via else labels[k][sid]
            continue
        if kind == "walk":
            _, from_sid, inside, from_label = parent
            parts.append(("walk", from_sid, sid, from_label[0], t, inside))
            sid = from_sid
            label = from_label  # the train arrival the walk started from
            continue
        # start
        parts.append(("start", sid, parent[1], t))
        break
    else:
        raise RuntimeError("journey reconstruction did not terminate")
    parts.reverse()
    return {"goal": goal, "final_walk": final_walk, "parts": parts,
            "arrive": _arrival(parts) + final_walk, "rides": sum(1 for p in parts if p[0] == "ride")}


def _arrival(parts):
    for p in reversed(parts):
        if p[0] == "ride":
            _, r, trip, i, j = p
            return r.starts[trip] + r.offsets[j]
        if p[0] == "walk":
            return p[4]
    return parts[-1][3]
