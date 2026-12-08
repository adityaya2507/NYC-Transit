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
export function navStages(option) {
  const stages = [];
  const legs = option.legs || [];
  legs.forEach((leg, i) => {
    const street = leg.kind === "walk" && !leg.transfer && (!leg.from?.id || !leg.to?.id) && Number.isFinite(leg.from?.lat) && Number.isFinite(leg.to?.lat);
    if (street) stages.push({ kind: "walk", leg, index: i });
    else if (leg.kind === "walk" || leg.kind === "transfer") stages.push({ kind: "change", leg, index: i });
    else {
      stages.push({ kind: "board", leg, index: i });
      stages.push({ kind: "ride", leg, index: i });
    }
  });
  stages.push({ kind: "arrived", leg: legs[legs.length - 1], index: legs.length });
  return stages;
}
