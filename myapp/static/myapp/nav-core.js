// Turn-by-turn guidance maths, kept free of the DOM so it can be tested in Node:
// where you are along a walking route, the next turn, how far to it, when to speak,
// and whether you've left the route (allowing for GPS wobble).
// Points are [lat, lon] arrays or {lat, lon} objects; distances are in metres.

const EARTH_M = 6371000;
const RAD = Math.PI / 180;

export const OFF_ROUTE_MIN_M = 30; // never call "off route" closer than this
export const OFF_ROUTE_ACCURACY_FACTOR = 1.5; // ...or within 1.5x the GPS accuracy
export const OFF_ROUTE_MAX_ACCURACY_M = 80; // fixes worse than this don't count at all
export const OFF_ROUTE_FIXES = 3; // this many fixes in a row, so one bad fix doesn't reroute
export const REROUTE_GAP_MS = 12000; // and at most one reroute this often
export const ARRIVED_M = 20; // within this of the destination (or the GPS accuracy, if worse, up to 40 m)
export const ARRIVED_MAX_M = 40;
export const SOON_M = 60; // "In 200 feet, turn left"
export const NOW_M = 15; // "Turn left"

const lat = (p) => (Array.isArray(p) ? p[0] : p.lat);
const lon = (p) => (Array.isArray(p) ? p[1] : p.lon);

/**
 * Count-once guard for usage events (/ops/metrics/): returns a function that calls `send(name)` the
 * first time it's given each name and ignores repeats, e.g. one `nav_arrived` per journey however
 * often the arrived stage is shown again.
 */
export function oncePerJourney(send) {
  const sent = new Set();
  return (name) => {
    if (sent.has(name)) return false;
    sent.add(name);
    send(name);
    return true;
  };
}

export function distanceM(a, b) {
  const dLat = (lat(b) - lat(a)) * RAD;
  const dLon = (lon(b) - lon(a)) * RAD * Math.cos(((lat(a) + lat(b)) / 2) * RAD);
  return EARTH_M * Math.hypot(dLat, dLon);
}

/** Compass bearing from a to b, 0 = north, 90 = east. */
export function bearing(a, b) {
  const y = Math.sin((lon(b) - lon(a)) * RAD) * Math.cos(lat(b) * RAD);
  const x = Math.cos(lat(a) * RAD) * Math.sin(lat(b) * RAD) - Math.sin(lat(a) * RAD) * Math.cos(lat(b) * RAD) * Math.cos((lon(b) - lon(a)) * RAD);
  return (Math.atan2(y, x) / RAD + 360) % 360;
}

/** "N", "NE", … for a bearing. */
export const compassPoint = (deg) => ["N", "NE", "E", "SE", "S", "SW", "W", "NW"][Math.round(((deg % 360) + 360) % 360 / 45) % 8];

/** Cumulative distance at each vertex of a line. */
export function cumulative(line) {
  const out = [0];
  for (let i = 1; i < line.length; i += 1) out.push(out[i - 1] + distanceM(line[i - 1], line[i]));
  return out;
}

/**
 * Nearest point on the line to p: {along (m from start), offset (m from the line), index (segment)}.
 * Flat-earth maths per segment: fine at walking scale.
 */
export function project(line, p, cum = cumulative(line)) {
  let best = { along: 0, offset: Infinity, index: 0 };
  const cos = Math.cos(lat(p) * RAD);
  const toXY = (q) => [(lon(q) - lon(p)) * RAD * EARTH_M * cos, (lat(q) - lat(p)) * RAD * EARTH_M];
  for (let i = 0; i < line.length - 1; i += 1) {
    const [ax, ay] = toXY(line[i]);
    const [bx, by] = toXY(line[i + 1]);
    const dx = bx - ax, dy = by - ay;
    const len2 = dx * dx + dy * dy;
    const t = len2 ? Math.max(0, Math.min(1, -(ax * dx + ay * dy) / len2)) : 0;
    const offset = Math.hypot(ax + t * dx, ay + t * dy);
    if (offset < best.offset) best = { along: cum[i] + t * (cum[i + 1] - cum[i]), offset, index: i };
  }
  if (line.length === 1) best = { along: 0, offset: distanceM(line[0], p), index: 0 };
  return best;
}

/** Where each step's manoeuvre happens along the line (metres from the start). */
export function stepPositions(line, steps, cum = cumulative(line)) {
  let floor = 0;
  return steps.map((step, i) => {
    if (i === steps.length - 1 && step.type === "arrive") return cum[cum.length - 1];
    const at = step.at ? project(line, step.at, cum).along : floor;
    floor = Math.max(floor, at); // manoeuvres come in order
    return floor;
  });
}

/**
 * Guidance at a point along a route: the next manoeuvre and the distance to it, plus what's left.
 * route = {geometry: [[lat, lon]…], steps: [...], distance_m, duration_s}
 */
export function guidance(route, along) {
  const line = route.geometry;
  const cum = route._cum || (route._cum = cumulative(line));
  const at = route._at || (route._at = stepPositions(line, route.steps || [], cum));
  const total = cum[cum.length - 1];
  const remaining = Math.max(0, total - along);
  // The next manoeuvre is the first one still ahead (a few metres of slack past each turn).
  let next = (route.steps || []).findIndex((s, i) => i > 0 && at[i] > along + 3);
  if (next === -1) next = (route.steps || []).length - 1;
  const step = route.steps?.[next] || null;
  const toNext = step ? Math.max(0, at[next] - along) : remaining;
  const secondsPerM = route.distance_m > 0 ? route.duration_s / route.distance_m : 0.8;
  return { next, step, toNext, remaining, remainingS: remaining * secondsPerM, total, current: route.steps?.[Math.max(0, next - 1)] || null };
}

/**
 * Every manoeuvre of a walking route, for the full instruction list: how far you walk to reach it
 * (from the previous one), how far it still is from `along`, and whether it's passed, next or ahead.
 */
export function turnList(route, along = 0) {
  const steps = route?.steps || [];
  if (!steps.length || !route.geometry?.length) return [];
  const g = guidance(route, along);
  const at = route._at;
  return steps.map((step, i) => ({
    index: i,
    step,
    walkM: i === 0 ? 0 : Math.max(0, at[i] - at[i - 1]),
    aheadM: Math.max(0, at[i] - along),
    state: i < g.next ? "done" : i === g.next ? "next" : "ahead",
  }));
}

/**
 * The next stops of a ride from `nowSeconds` (stop times from the timetable or bus schedule, shifted by
 * the caller if the ride left late): the next `count`, plus your stop if it's further on
 * (`gap: true` before it). Untimed rides get no times.
 */
export function upcomingStops(leg, nowSeconds, count = 3) {
  const stops = leg?.stops || [];
  if (stops.length < 2) return [];
  const timed = stops.every((s) => Number.isFinite(s.time));
  let i = timed ? stops.findIndex((s) => s.time > nowSeconds) : 1;
  if (i === -1) i = stops.length - 1;
  i = Math.max(1, i);
  const row = (s, k, gap = false) => ({ name: s.name, time: timed ? s.time : null, yours: k === stops.length - 1, gap });
  const out = stops.slice(i, i + count).map((s, k) => row(s, i + k));
  if (i + count < stops.length) out.push(row(stops[stops.length - 1], stops.length - 1, i + count < stops.length - 1));
  return out;
}

// ---------- Missed trains and connections ----------

export const MISSED_AFTER_S = 180; // this long past the planned time with nothing live: it has probably left
/**
 * The same for a bus or shuttle bus (CL-43). Street traffic often keeps a bus several minutes behind its
 * published time (a bus up to 5 minutes late is commonly counted as on time), so with no live position
 * "it has left" after 3 minutes sends riders to replan for a bus that is still coming. Trains keep 3.
 */
export const BUS_MISSED_AFTER_S = 360;
export const LATE_GRACE_S = 90; // live times are whole minutes, so ignore smaller differences than this
const UNKNOWN_CHANGE_MIN = 2; // changing trains, when the trip doesn't say how long it takes

/** When the next live train or bus leaves (epoch s), or null when none of the times read at `readAt` is still ahead. */
export function nextLive(departures, readAt, now) {
  const ahead = (departures || []).filter((m) => m >= 0).map((m) => readAt + m * 60).filter((at) => at >= now - 30);
  return ahead.length ? Math.min(...ahead) : null;
}

/**
 * The train or bus you can still catch for this ride, standing where it leaves from.
 * departures = minutes until each live one, as read at `readAt` (epoch s). Returns {at, late, overdue}:
 * at = when it leaves (null if there's no saying), late = seconds after the planned one (0 if about the
 * same), overdue = the planned one should have left and nothing live says when the next one is.
 */
export function boarding(leg, departures, readAt, now) {
  const planned = Number.isFinite(leg?.depart) ? leg.depart : null;
  const lateBy = (at) => (planned !== null && at - planned > LATE_GRACE_S ? at - planned : 0);
  const live = nextLive(departures, readAt, now);
  if (live !== null) {
    const at = Math.max(now, live);
    return { at, late: lateBy(at), overdue: false };
  }
  if (planned === null) return { at: null, late: 0, overdue: false };
  if (now - planned > (busLike(leg) ? BUS_MISSED_AFTER_S : MISSED_AFTER_S)) return { at: null, late: now - planned, overdue: true };
  return { at: Math.max(now, planned), late: 0, overdue: false };
}

/** Tapping "I'm on the train" up to this early is still the planned train, waiting at the platform. */
export const EARLY_TAP_S = 60;

/** Seconds the train you just boarded runs behind the planned one; negative when it's an earlier train, or its stops
 * would be counted late and "get off" said after yours (N1). */
export function boardedShift(leg, now) {
  if (!Number.isFinite(leg?.depart)) return 0;
  const late = now - leg.depart;
  return late < 0 && late >= -EARLY_TAP_S ? 0 : late;
}

/** Seconds a ride takes. */
export const rideSeconds = (leg) =>
  (Number.isFinite(leg.arrive) && Number.isFinite(leg.depart) ? leg.arrive - leg.depart : (leg.minutes || 0) * 60);

/**
 * Follow the legs still ahead, starting at `at` (epoch s). Returns {arrive, missed}: when you'd get
 * there, and the first ride that leaves before you reach it (null if none). After a missed one the
 * time is an estimate: the one after it is taken to be `late` seconds behind, as your first one was.
 */
export function tripAhead(legs, at, { late = 0, pace = (seconds) => seconds } = {}) {
  let missed = null;
  legs.forEach((leg, i) => {
    if (leg.kind === "ride") {
      if (Number.isFinite(leg.depart)) {
        if (at - leg.depart > LATE_GRACE_S) {
          missed = missed || leg;
          at = Math.max(at, leg.depart + late);
        } else at = Math.max(at, leg.depart);
      }
      at += rideSeconds(leg);
    } else if (leg.kind === "transfer") {
      // In a timed trip `minutes` includes the wait, which the next departure already gives.
      const timed = Number.isFinite(legs[i + 1]?.depart);
      const minutes = Number.isFinite(leg.change_minutes) ? leg.change_minutes
        : timed ? Math.min(leg.minutes || 0, UNKNOWN_CHANGE_MIN) : leg.minutes || 0;
      at += minutes * 60;
    } else at += leg.transfer ? (leg.minutes || 0) * 60 : pace((leg.minutes || 0) * 60);
  });
  return { arrive: at, missed };
}

/**
 * Off-route detector with patience: call with each fix; it says when to reroute.
 * state = {count, lastReroute}; returns {off, reroute}
 */
export function offRouteCheck(state, offsetM, accuracyM, nowMs) {
  if (!Number.isFinite(accuracyM) || accuracyM > OFF_ROUTE_MAX_ACCURACY_M) return { off: false, reroute: false };
  const limit = Math.max(OFF_ROUTE_MIN_M, accuracyM * OFF_ROUTE_ACCURACY_FACTOR);
  if (offsetM <= limit) { state.count = 0; return { off: false, reroute: false }; }
  state.count = (state.count || 0) + 1;
  const reroute = state.count >= OFF_ROUTE_FIXES && nowMs - (state.lastReroute || 0) >= REROUTE_GAP_MS;
  if (reroute) { state.lastReroute = nowMs; state.count = 0; }
  return { off: true, reroute };
}

// Riding past your stop or the wrong way (CL-58), from the GPS. Underground there is no fix, and the last one
// can be from the street above the station you boarded at, so only fresh, sharp fixes count, and two of them.
export const RIDE_CHECK_MAX_ACCURACY_M = 50; // vaguer fixes don't count
export const RIDE_CHECK_FRESH_MS = 30000; // nor older ones
export const RIDE_OFF_MIN_M = 400; // this far beyond the stop (or 3x the accuracy, if more): well clear of the platform
export const RIDE_OFF_ACCURACY_FACTOR = 3;
export const RIDE_OFF_FIXES = 2; // this many fixes in a row agree...
export const RIDE_OFF_SPAN_MS = 20000; // ...at least this far apart, so one stray fix never raises it
export const RIDE_OFF_GAP_MS = 60000; // unconfirmed evidence older than this is dropped, not paired with a later fix
export const FIX_FUTURE_SKEW_MS = 5000; // a capture time this far ahead of the phone's clock isn't trusted

/**
 * When the phone took a fix (position.timestamp), in ms, or null if it gives none we can trust. A callback can
 * arrive long after the fix was taken, so freshness is judged from this, not from when the callback ran. A time
 * slightly in the future (clock skew) is clamped to now; one further ahead, or missing, is null.
 */
export function captureTime(timestamp, nowMs) {
  const ts = timestamp instanceof Date ? timestamp.getTime() : Number(timestamp);
  if (timestamp === null || timestamp === undefined || !Number.isFinite(ts) || ts <= 0 || ts > nowMs + FIX_FUTURE_SKEW_MS) return null;
  return Math.min(ts, nowMs);
}

/**
 * Is the rider past the stop they should get off at ("past"), or heading away from the stop they boarded at,
 * the other way ("away")? shape = the ride's line from where you board to where you get off; fix = a phone
 * fix {lat, lon, accuracy, at}, with at = when the phone took it (captureTime). state = {} kept for the ride. Returns {kind, at: {lat, lon}} once
 * RIDE_OFF_FIXES fresh, sharp fixes beyond one end of the ride, RIDE_OFF_SPAN_MS apart, say so, and keeps it
 * until a fresh, sharp fix is back along the ride; otherwise null. Unconfirmed evidence lapses after
 * RIDE_OFF_GAP_MS without a usable fix; a confirmed warning stays through a tunnel. A fix beside the middle of the ride (another
 * branch, a curve the shape cuts) never raises it: the rider is asked, never told, so it errs towards silence.
 */
export function rideCheck(state, shape, fix, nowMs) {
  const usable = shape?.length >= 2 && fix && Number.isFinite(fix.lat) && Number.isFinite(fix.accuracy)
    && fix.accuracy <= RIDE_CHECK_MAX_ACCURACY_M && nowMs - fix.at <= RIDE_CHECK_FRESH_MS && fix.at > (state.seen ?? -Infinity);
  if (!usable) return state.alarm || null;
  state.seen = fix.at; // each fix counts once, however often the screen is drawn
  const cum = cumulative(shape);
  const total = cum[cum.length - 1];
  const { along } = project(shape, fix, cum);
  const limit = Math.max(RIDE_OFF_MIN_M, RIDE_OFF_ACCURACY_FACTOR * fix.accuracy);
  let kind = null;
  if (along >= total - 1 && distanceM(fix, shape[shape.length - 1]) > limit) kind = "past";
  else if (along <= 1 && distanceM(fix, shape[0]) > limit) kind = "away";
  if (!kind) {
    state.kind = null;
    state.count = 0;
    state.alarm = null;
    state.last = fix.at;
    return null;
  }
  const lapsed = !state.alarm && fix.at - (state.last ?? fix.at) > RIDE_OFF_GAP_MS;
  if (state.kind !== kind || lapsed) Object.assign(state, { kind, count: 0, first: fix.at });
  state.count += 1;
  state.last = fix.at;
  if (state.count >= RIDE_OFF_FIXES && fix.at - state.first >= RIDE_OFF_SPAN_MS) state.alarm = { kind, at: { lat: fix.lat, lon: fix.lon } };
  else if (state.alarm?.kind !== kind) state.alarm = null;
  if (state.alarm) state.alarm.at = { lat: fix.lat, lon: fix.lon };
  return state.alarm;
}

export const arrived = (distanceToEndM, accuracyM) =>
  distanceToEndM <= Math.min(ARRIVED_MAX_M, Math.max(ARRIVED_M, Number.isFinite(accuracyM) ? accuracyM : ARRIVED_M));

/**
 * What to say for the next manoeuvre, once each: "soon" at SOON_M, "now" at NOW_M.
 * spoken = Set of keys already said. Returns "soon" | "now" | null.
 */
export function announcement(spoken, stepIndex, toNextM) {
  if (toNextM <= NOW_M && !spoken.has(`${stepIndex}:now`)) { spoken.add(`${stepIndex}:now`); spoken.add(`${stepIndex}:soon`); return "now"; }
  if (toNextM <= SOON_M && !spoken.has(`${stepIndex}:soon`)) { spoken.add(`${stepIndex}:soon`); return "soon"; }
  return null;
}

/**
 * Fixes worse than this (metres) can't tell which corner the rider is at: simulated walks with
 * ±40 m fixes said "turn now" more than 40 m before the corner in 9% of walks (±80 m: 29%), ±25 m
 * in under 2% (CL-41). Above it, a turn is named by its street, with no distance and no "now".
 */
export const CUE_UNSURE_ACCURACY_M = 30;

/**
 * announcement() with the GPS taken into account: "soon" | "now" | "soonUnsure" | "nowUnsure" | null.
 * The *Unsure cues are for a fix that can't place the rider within a corner: same moments, same
 * once-only keys (so a cue is never said twice when the GPS improves), different words.
 * Unknown accuracy keeps the plain cues (a phone always reports one; tests and old saves may not).
 */
export function turnCue(spoken, stepIndex, toNextM, accuracyM) {
  const cue = announcement(spoken, stepIndex, toNextM);
  if (!cue) return null;
  return Number.isFinite(accuracyM) && accuracyM > CUE_UNSURE_ACCURACY_M ? `${cue}Unsure` : cue;
}

/**
 * The words for a weak-GPS cue (CL-42): the i18n key for "soonUnsure" | "nowUnsure", else null.
 * At a turn the advice is to check the street sign; at the end of the walk there is no sign to
 * check, so "nowUnsure" on the arrive step says the place is close and to look for its entrance
 * or address instead.
 */
export function unsureCueKey(cue, step) {
  if (cue === "soonUnsure") return "nav.soonUnsure";
  if (cue !== "nowUnsure") return null;
  return step?.type === "arrive" ? "nav.arriveUnsure" : "nav.nowUnsure";
}

/** Which side something is on when walking with this heading: "left" | "right" | "ahead". */
export function sideOf(heading, from, target) {
  const diff = ((bearing(from, target) - heading + 540) % 360) - 180;
  if (Math.abs(diff) < 25) return "ahead";
  return diff < 0 ? "left" : "right";
}

/** A straight "route" for when the walking router can't answer: honest, one step. */
export function straightRoute(from, to) {
  const d = distanceM(from, to);
  return {
    estimated: true, distance_m: d, duration_s: d / 1.3 * 1.25,
    geometry: [[lat(from), lon(from)], [lat(to), lon(to)]],
    steps: [{ type: "head", modifier: "", name: "", distance_m: d, at: [lat(from), lon(from)], compass: compassPoint(bearing(from, to)) },
      { type: "arrive", modifier: "", name: "", distance_m: 0, at: [lat(to), lon(to)] }],
  };
}

/** The stages of a trip option for live navigation. */
/**
 * The AirTrain step of a JFK trip (airtrain.py marks the walk to or from the terminals `how: "airtrain"`):
 * its title and how it works, as [i18n key, values] pairs, or null for any other leg. Navigation shows this
 * instead of "walk to Terminal 4" or "go to the other platform", since the rider leaves fare control and
 * takes the AirTrain there.
 */
export function airtrainStep(leg) {
  if (leg?.how !== "airtrain") return null;
  const every = leg.airtrain?.every_min || [];
  return {
    title: leg.to?.id ? ["airtrain.stepFrom", { place: leg.to.name || "" }] : ["airtrain.stepTo", {}],
    how: ["airtrain.stepHow", { min: every[0] ?? "", max: every[1] ?? "", allow: Math.max(1, Math.round(leg.minutes || 0)) }],
  };
}

/** Replacement shuttle buses for planned work (CL-38): ridden like a bus, from a stop outside the station. */
export const SHUTTLE = "shuttle";
export const isShuttle = (leg) => leg?.mode === SHUTTLE;
/** On the street at a stop, waiting for a bus: a bus, or a shuttle bus. */
export const busLike = (leg) => leg?.mode === "bus" || isShuttle(leg);

/**
 * How to make a change, as an [i18n key, values] pair: the same platform, the other one, out to the bus or
 * shuttle bus stop, or off the shuttle bus and into the station. `toward`: where the next ride goes.
 */
export function changeHow(leg, toward = "") {
  const place = leg?.at?.name || "";
  switch (leg?.how) {
    case "shuttle_stop": return ["shuttle.waitHere", { place }];
    case "from_shuttle": return ["shuttle.enter", { place }];
    case "bus_stop": return ["bus.waitHere", { place }];
    case "ferry_landing": return ["nycferry.waitHere", { place }]; // NYC Ferry or the Staten Island Ferry (#163)
    case "same_platform": return ["trip.howSame", {}];
    default: return ["trip.howOther", { place: toward }];
  }
}

export function navStages(option) {
  const stages = [];
  const legs = option.legs || [];
  legs.forEach((leg, i) => {
    const street = leg.kind === "walk" && !leg.transfer && (!leg.from?.id || !leg.to?.id) && Number.isFinite(leg.from?.lat) && Number.isFinite(leg.to?.lat);
    if (leg.how === "airtrain") stages.push({ kind: "change", leg, index: i, airtrain: true }); // never a street walk
    else if (street) stages.push({ kind: "walk", leg, index: i });
    else if (leg.kind === "walk" || leg.kind === "transfer") stages.push({ kind: "change", leg, index: i });
    else {
      stages.push({ kind: "board", leg, index: i });
      stages.push({ kind: "ride", leg, index: i });
    }
  });
  stages.push({ kind: "arrived", leg: legs[legs.length - 1], index: legs.length });
  return stages;
}

// ---------- GPS clean-up for walking (Manhattan's tall buildings make fixes jump) ----------

export const MAX_WALK_SPEED_MS = 4; // faster than a run between two fixes: probably a jump...
export const JUMP_CONFIRM_M = 25; // ...unless the next fix agrees with it (then you really moved)
export const BAD_ACCURACY_M = 120; // fixes worse than this are ignored while we have a better one
export const SNAP_MIN_M = 15; // show the dot on the route when it's this close (or within its accuracy, up to 35 m)
export const SNAP_MAX_M = 35;
export const STILL_MS = 0.6; // slower than this, GPS headings are noise

/**
 * Decide what to do with a new fix while walking: accept it, or hold it as a possible jump.
 * state = {last, held}; returns the fix to use, or null to ignore this one.
 */
export function filterFix(state, fix) {
  const last = state.last;
  if (!last) { state.last = fix; return fix; }
  if (fix.accuracy > BAD_ACCURACY_M && last.accuracy <= BAD_ACCURACY_M && fix.at - last.at < 30000) return null;
  const seconds = Math.max(1, (fix.at - last.at) / 1000);
  const jumped = distanceM(last, fix) / seconds > MAX_WALK_SPEED_MS && distanceM(last, fix) > Math.max(fix.accuracy, last.accuracy);
  if (jumped) {
    const held = state.held;
    state.held = fix;
    if (!held || distanceM(held, fix) > JUMP_CONFIRM_M) return null; // wait for a second opinion
  }
  state.held = null;
  state.last = fix;
  return fix;
}

/**
 * Blend a new fix with the previous estimate, trusting each by its accuracy (a simple Kalman
 * step): a sharp fix moves the dot almost all the way, a vague one only nudges it.
 */
export function smooth(prev, fix, walkMs = 1.4) {
  if (!prev) return { ...fix };
  const dt = Math.max(0, (fix.at - prev.at) / 1000);
  const varPrev = prev.accuracy ** 2 + (walkMs * dt) ** 2; // we may have walked since
  // Far outside what the old estimate allows (after a ride, a long gap): start again from the fix.
  if (distanceM(prev, fix) > 3 * Math.sqrt(varPrev) + fix.accuracy) return { ...fix };
  const varFix = Math.max(1, fix.accuracy) ** 2;
  const k = varPrev / (varPrev + varFix);
  return {
    lat: prev.lat + k * (fix.lat - prev.lat),
    lon: prev.lon + k * (fix.lon - prev.lon),
    accuracy: Math.sqrt((varPrev * varFix) / (varPrev + varFix)),
    at: fix.at,
  };
}

// Following the route (matchRoute): what a walker plausibly does between two fixes.
const MATCH_PACE_MS = 1.3; // an ordinary walk
const MATCH_FAST_MS = 2.5; // nobody walks faster for long
const MATCH_SIGMA_SHARE = 0.6; // a phone's "accuracy" is a radius; this much of it in each direction
const MATCH_MIN_SIGMA_M = 5; // no fix is better than this in a city, whatever the phone says
const MATCH_WANDER_M = 12; // how far the distance walked can differ from the usual pace (plus half of it)
const MATCH_NEAR_M = 40; // the smoothed position is looked for this close to the matched place
const MATCH_BACK_WEIGHT = 2; // going back along the route is less likely than being slow
const MATCH_JUMP_COST = 25; // moving to a part you can't have walked to: possible (a shortcut), but it needs proof
const MATCH_START_COST = 6; // before the first fix, prefer the start of the route: this much against anywhere...
const MATCH_START_M = 60; // ...further along than this many metres for each point of it

/**
 * Where on a walking route a fix is: {along, offset, index}, like project(), but it remembers. The nearest
 * point isn't enough when a route goes out and back on one street, or down one side of an avenue and up the
 * other. This keeps a score for every part of the route (how badly the fixes so far fit having walked there)
 * and picks the best: a small hidden Markov model. A shortcut is accepted once the fixes make the case for it.
 * The memory lives on the route object, so a new route starts fresh; asking again with the same fix gives
 * the same answer. Give it the phone's own fixes: smoothed ones repeat each other's errors. `smoothed`, if
 * given, only decides the exact point near the place found, so the dot moves steadily.
 */
export function matchRoute(route, fix, smoothed = null) {
  const line = route.geometry;
  const cum = route._cum || (route._cum = cumulative(line));
  const memory = route._match;
  if (memory && memory.at === fix.at) return memory.place;
  if (line.length < 2) return project(line, fix, cum);
  const accuracy = Number.isFinite(fix.accuracy) ? fix.accuracy : SNAP_MAX_M;
  const sigma = Math.max(MATCH_MIN_SIGMA_M, accuracy * MATCH_SIGMA_SHARE);
  const seconds = memory ? Math.max(0, (fix.at - memory.at) / 1000) : 0;
  const pace = MATCH_PACE_MS * seconds;
  const wander = MATCH_WANDER_M + pace / 2 + sigma; // the fixes themselves are this uncertain
  const move = (metres) => {
    if (metres > MATCH_FAST_MS * seconds + 2 * wander) return MATCH_JUMP_COST;
    const cost = ((metres - pace) / wander) ** 2 * (metres < 0 ? MATCH_BACK_WEIGHT : 1);
    return Math.min(MATCH_JUMP_COST, cost);
  };
  const places = [];
  let best = null;
  for (let i = 0; i < line.length - 1; i += 1) {
    const p = project([line[i], line[i + 1]], fix, [cum[i], cum[i + 1]]);
    let history = Infinity;
    if (memory) for (const m of memory.places) history = Math.min(history, m.cost + move(p.along - m.along));
    else history = Math.min(MATCH_START_COST, p.along / MATCH_START_M);
    const place = { along: p.along, offset: p.offset, index: i, cost: history + (p.offset / sigma) ** 2 };
    places.push(place);
    if (!best || place.cost < best.cost) best = place;
  }
  const least = best.cost;
  places.forEach((p) => { p.cost -= least; });
  let place = { along: best.along, offset: best.offset, index: best.index };
  if (smoothed) {
    let close = null;
    for (let i = 0; i < line.length - 1; i += 1) {
      const p = project([line[i], line[i + 1]], smoothed, [cum[i], cum[i + 1]]);
      if (Math.abs(p.along - best.along) <= MATCH_NEAR_M + accuracy && (!close || p.offset < close.offset)) close = { ...p, index: i };
    }
    if (close) place = close;
  }
  route._match = { at: fix.at, places, place };
  return place;
}

const ARRIVED_REMAINING_M = 60; // "there" by distance only counts this near the end of the route...
export const ARRIVED_FIXES = 4; // ...or when you've stayed there (you took a shortcut)

/**
 * Have you reached the end of this walk? Near the door isn't enough if the route still goes round the
 * block to it, unless you come back from further away and stay near it for ARRIVED_FIXES fixes (you may
 * well have started across the street from the door).
 */
export function reachedEnd(route, fix, place) {
  const line = route.geometry;
  const cum = route._cum || (route._cum = cumulative(line));
  const remaining = cum[cum.length - 1] - place.along;
  if (remaining < 10 && place.offset < 25) return true;
  const toDoor = distanceM(fix, line[line.length - 1]);
  const near = arrived(toDoor, fix.accuracy);
  if (route._nearAt !== fix.at) {
    route._nearAt = fix.at;
    route._wasAway = route._wasAway || toDoor > ARRIVED_REMAINING_M;
    route._near = near && route._wasAway ? (route._near || 0) + 1 : 0;
  }
  return near && (remaining <= ARRIVED_REMAINING_M || route._near >= ARRIVED_FIXES);
}

/** Snap a point onto the route when it's plainly on it: {lat, lon, snapped}. `place` = from matchRoute. */
export function snapToRoute(line, point, accuracy, cum = cumulative(line), place = null) {
  const p = place || project(line, point, cum);
  const limit = Math.min(SNAP_MAX_M, Math.max(SNAP_MIN_M, accuracy || 0));
  if (p.offset > limit) return { lat: point.lat, lon: point.lon, snapped: false, along: p.along, offset: p.offset };
  const at = pointAlong(line, p.along, cum);
  return { lat: at[0], lon: at[1], snapped: true, along: p.along, offset: p.offset };
}

/** The point `along` metres from the start of the line. */
export function pointAlong(line, along, cum = cumulative(line)) {
  for (let i = 1; i < line.length; i += 1) {
    if (cum[i] >= along) {
      const seg = cum[i] - cum[i - 1] || 1;
      const f = (along - cum[i - 1]) / seg;
      return [lat(line[i - 1]) + f * (lat(line[i]) - lat(line[i - 1])), lon(line[i - 1]) + f * (lon(line[i]) - lon(line[i - 1]))];
    }
  }
  const end = line[line.length - 1];
  return [lat(end), lon(end)];
}

/** The route's own direction at `along` (steady, unlike GPS or compass headings). */
export function routeBearing(line, along, cum = cumulative(line)) {
  const ahead = pointAlong(line, Math.min(cum[cum.length - 1], along + 8), cum);
  const here = pointAlong(line, Math.max(0, along - 2), cum);
  return bearing(here, ahead);
}

/** Circular average for headings, so 350° and 10° blend to 0°, not 180°. */
export function blendHeading(prev, next, weight = 0.35) {
  if (!Number.isFinite(prev)) return next;
  if (!Number.isFinite(next)) return prev;
  const diff = ((next - prev + 540) % 360) - 180;
  return (prev + weight * diff + 360) % 360;
}

/** How close to zoom: in tight near a turn, wider on a long straight. */
export function cameraZoom(toNextM) {
  if (toNextM <= 60) return 19;
  if (toNextM <= 250) return 18;
  return 17;
}
