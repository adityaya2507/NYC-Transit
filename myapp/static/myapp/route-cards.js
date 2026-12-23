// Pure GM-04 route comparison & safety-preserving alert hierarchy helpers.
// Kept DOM-free so they can be unit-tested independently and imported cleanly
// by trip.js once active Claude trip.js PRs (#35/#37/#43/#46) land.

const SAFETY_TYPES = /\b(elevator|escalator|accessible|accessibility|step-free|closure|closed|suspended|suspension|emergency|police|fire|medical|signal|evacuat)\b/i;
const SEVERE_EFFECTS = new Set(["NO_SERVICE", "SUSPENDED", "REDUCED_SERVICE", "SIGNIFICANT_DELAYS", "DETOUR", "STOP_MOVED"]);
const PLANNED_TYPES = /\b(planned|work|notice|advisory|reminder|info)\b/i;

const MODE_LABELS = {
  subway: "subway",
  train: "subway",
  bus: "bus",
  ferry: "ferry",
  nyc_ferry: "nyc_ferry",
  lirr: "lirr",
  mnr: "mnr",
  "metro-north": "mnr",
  path: "path",
  airtrain: "airtrain",
  citibike: "citibike",
  bike: "citibike",
  walk: "walk",
};

/**
 * Normalize a leg's transit mode token for consistent badges & CSS styling.
 * @param {object} leg
 * @returns {string}
 */
export function normalizeMode(leg) {
  if (!leg) return "subway";
  const raw = String(leg.mode || leg.kind || "").toLowerCase();
  if (MODE_LABELS[raw]) return MODE_LABELS[raw];
  const route = String(leg.route || "").toUpperCase();
  if (/^(HUDSON|HARLEM|NEW HAVEN|PASCACK|PORT JERVIS)/.test(route) || leg.mnr) return "mnr";
  if (/^(BM|BXM|QM|SIM|X)\d/.test(route) || /^[BMQS]\d/.test(route)) return "bus";
  return "subway";
}

/**
 * True when an alert relates to rider safety, step-free accessibility, closures,
 * or severe service disruption and must NEVER be collapsed into a secondary chip.
 * @param {object} alert
 * @returns {boolean}
 */
export function isSafetyCriticalAlert(alert) {
  if (!alert) return false;
  if (alert.safety === true || alert.accessibility === true || alert.pinned === true) return true;
  const effect = String(alert.effect || "").toUpperCase();
  if (SEVERE_EFFECTS.has(effect)) return true;
  const haystack = `${alert.type || ""} ${alert.header || ""} ${alert.title || ""} ${alert.severity || ""}`;
  if (SAFETY_TYPES.test(haystack)) return true;
  return String(alert.severity || "").toLowerCase() === "high";
}

/**
 * Partition trip advisories into:
 * - `pinned`: safety, accessibility, severe disruptions, or active alerts directly on the rider's legs (always visible)
 * - `collapsible`: lower-priority planned work, off-segment, or informational notices (compact "+N notices" chip)
 *
 * @param {Array<object>} alerts
 * @param {Array<string>} [legRoutes] Routes actually ridden on this option
 * @returns {{ pinned: Array<object>, collapsible: Array<object> }}
 */
export function partitionTripAlerts(alerts = [], legRoutes = []) {
  const activeRoutes = new Set((legRoutes || []).map((r) => String(r).toUpperCase()));
  const pinned = [];
  const collapsible = [];

  for (const alert of alerts || []) {
    if (!alert || alert.active === false) continue;
    if (isSafetyCriticalAlert(alert)) {
      pinned.push(alert);
      continue;
    }
    const alertRoutes = Array.isArray(alert.routes) ? alert.routes.map((r) => String(r).toUpperCase()) : [];
    const onLeg = activeRoutes.size === 0 || alertRoutes.some((r) => activeRoutes.has(r));
    const isPlanned = alert.planned === true || PLANNED_TYPES.test(`${alert.type || ""} ${alert.header || ""}`);
    if (onLeg && !isPlanned) pinned.push(alert);
    else collapsible.push(alert);
  }

  return { pinned, collapsible };
}

/**
 * Derive an honest fare descriptor without inventing unverified prices.
 * @param {object} option
 * @param {number|null} [fallbackFare]
 * @returns {{ kind: "free"|"known"|"plus_lirr"|"plus_mnr"|"separate_ticket"|"unknown", amount: number|null }}
 */
export function describeOptionFare(option, fallbackFare = null) {
  if (!option) return { kind: "unknown", amount: null };
  const total = Number.isFinite(option.fare?.total) ? option.fare.total : (Number.isFinite(fallbackFare) ? fallbackFare : null);
  if (option.fare?.lirr_unpriced || option.lirr) return { kind: "plus_lirr", amount: total };
  if (option.fare?.mnr_unpriced || option.mnr) return { kind: "plus_mnr", amount: total };
  if (option.fare?.separate_ticket || option.airtrain || option.nyc_ferry) return { kind: "separate_ticket", amount: total };
  if (total === 0 || option.walk_only) return { kind: "free", amount: 0 };
  if (Number.isFinite(total)) return { kind: "known", amount: total };
  return { kind: "unknown", amount: null };
}

/**
 * Derive an honest data-freshness label so scheduled/stale feeds are never labelled live.
 * @param {object} option
 * @returns {"live"|"mixed"|"scheduled"|"stale"|"outdated"}
 */
export function describeFreshness(option) {
  if (!option) return "scheduled";
  const legs = Array.isArray(option.legs) ? option.legs : [];
  if (legs.some((l) => l.schedule_outdated)) return "outdated";
  if (option.stale === true || legs.some((l) => l.stale === true)) return "stale";
  const rideLegs = legs.filter((l) => l.kind === "ride" || (l.mode && l.mode !== "walk"));
  if (!rideLegs.length) return "scheduled";
  const liveCount = rideLegs.filter((l) => l.live === true || l.realtime === true).length;
  if (liveCount === rideLegs.length) return "live";
  if (liveCount > 0) return "mixed";
  return "scheduled";
}

/**
 * Summarize a trip option into consistent fields for comparison cards.
 * @param {object} option
 * @param {{ fallbackFare?: number|null, alerts?: Array<object> }} [opts]
 */
export function summarizeRouteOption(option, { fallbackFare = null, alerts = [] } = {}) {
  const legs = Array.isArray(option?.legs) ? option.legs : [];
  const rideLegs = legs.filter((l) => l.kind === "ride" || (l.mode && l.mode !== "walk"));
  const walkLegs = legs.filter((l) => l.kind === "walk" || l.mode === "walk");

  const walkMin = Number.isFinite(option?.walk_min)
    ? option.walk_min
    : walkLegs.reduce((sum, l) => sum + (Number.isFinite(l.minutes) ? l.minutes : 0), 0);
  const walkM = Number.isFinite(option?.walk_m)
    ? option.walk_m
    : walkLegs.reduce((sum, l) => sum + (Number.isFinite(l.distance_m) ? l.distance_m : 0), 0);

  const transfers = Number.isFinite(option?.transfers)
    ? option.transfers
    : Math.max(0, rideLegs.length - 1);

  const modes = [...new Set(rideLegs.map(normalizeMode))];
  const legRoutes = [...new Set(rideLegs.map((l) => l.route).filter(Boolean))];
  const accessibility = option?.step_free_status
    || (option?.step_free === true ? "verified" : "standard");

  return {
    minutes: Number.isFinite(option?.minutes) ? option.minutes : (Number.isFinite(option?.total_min) ? option.total_min : null),
    walkMin,
    walkM,
    transfers,
    modes,
    legRoutes,
    fare: describeOptionFare(option, fallbackFare),
    freshness: describeFreshness(option),
    accessibility,
    alerts: partitionTripAlerts(alerts, legRoutes),
  };
}

/**
 * Assign non-mutating comparison badges across candidate options.
 * @param {Array<object>} options
 * @returns {Array<Array<string>>} Parallel array of badge keys per option
 */
export function tagRouteOptions(options = []) {
  if (!Array.isArray(options) || options.length === 0) return [];
  const summaries = options.map((opt) => summarizeRouteOption(opt));
  const minTime = Math.min(...summaries.map((s) => (Number.isFinite(s.minutes) ? s.minutes : Infinity)));
  const minTransfers = Math.min(...summaries.map((s) => s.transfers));
  const minWalk = Math.min(...summaries.map((s) => s.walkMin));

  return summaries.map((s) => {
    const tags = [];
    if (options.length > 1 && s.minutes === minTime) tags.push("fastest");
    if (options.length > 1 && s.transfers === minTransfers && minTransfers === 0) tags.push("direct");
    else if (options.length > 1 && s.transfers === minTransfers && tags.length === 0) tags.push("fewest_transfers");
    if (options.length > 1 && s.walkMin === minWalk && s.walkMin < 10 && minWalk < Math.max(...summaries.map((x) => x.walkMin))) {
      tags.push("least_walk");
    }
    if (s.accessibility === "verified") tags.push("step_free_verified");
    return tags;
  });
}
