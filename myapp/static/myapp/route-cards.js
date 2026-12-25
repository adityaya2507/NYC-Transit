// Pure GM-04 route comparison & safety-preserving alert hierarchy helpers.
// Kept DOM-free so they can be unit-tested independently and imported cleanly
// by trip.js once active Claude trip.js PRs settle.

import { isBus, isLirr, isMnr } from "./components.js";

const SAFETY_TYPES = /\b(elevator|escalator|accessible|accessibility|step-free|closure|closed|skip(?:ped|ping)?|bypass(?:ed|ing)?|shuttle\s+bus|suspended|suspension|emergency|police|fire|medical|signal|evacuat)\b/i;
const SEVERE_EFFECTS = new Set(["NO_SERVICE", "SUSPENDED", "REDUCED_SERVICE", "SIGNIFICANT_DELAYS", "DETOUR", "STOP_MOVED"]);
const PLANNED_TYPES = /\b(planned|work|notice|advisory|reminder|info)\b/i;
const KNOWN_SEVERITIES = new Set(["low", "minor", "medium", "moderate", "high", "severe", "critical", "good", "bad", "planned"]);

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
  transfer: "transfer",
};

/**
 * Normalize a leg's transit mode token for consistent badges & CSS styling,
 * recognizing actual MTA route IDs (`LIRR-*`, `MNR-*`, bus codes) and preserving
 * street-walk vs inside-station transfer distinctions.
 * @param {object} leg
 * @returns {string}
 */
export function normalizeMode(leg) {
  if (!leg) return "subway";
  if (leg.kind === "transfer") return "transfer";
  if (leg.kind === "walk") return leg.how === "inside" ? "transfer" : "walk";

  const route = String(leg.route || "");
  if (isLirr(route)) return "lirr";
  if (isMnr(route)) return "mnr";
  if (isBus(route)) return "bus";

  const raw = String(leg.mode || leg.kind || "").toLowerCase();
  if (MODE_LABELS[raw]) return MODE_LABELS[raw];
  if (leg.mnr || /^(HUDSON|HARLEM|NEW HAVEN|NEW CANAAN|DANBURY|WATERBURY)/i.test(route)) return "mnr";
  if (leg.lirr || /^LIRR-/i.test(route)) return "lirr";
  return "subway";
}

/**
 * True when an alert relates to rider safety, step-free accessibility, skipped stops,
 * closures, severe service disruption, or has an unknown severity that should not be hidden.
 * Checks `header`, `description`, `title`, `type`, and `effect`.
 * @param {object} alert
 * @returns {boolean}
 */
export function isSafetyCriticalAlert(alert) {
  if (!alert) return false;
  if (alert.safety === true || alert.accessibility === true || alert.pinned === true) return true;
  const effect = String(alert.effect || "").toUpperCase();
  if (SEVERE_EFFECTS.has(effect)) return true;
  const sev = String(alert.severity || "").toLowerCase().trim();
  if (sev === "high" || sev === "severe" || sev === "critical" || sev === "bad") return true;
  if (sev && !KNOWN_SEVERITIES.has(sev)) return true; // unknown severity stays visible
  const haystack = `${alert.type || ""} ${alert.header || ""} ${alert.title || ""} ${alert.description || ""}`;
  return SAFETY_TYPES.test(haystack);
}

/**
 * Partition trip advisories into:
 * - `pinned`: safety, accessibility, skipped stops/closures, severe disruptions, unknown-route alerts,
 *   or active alerts directly on the rider's legs (always visible)
 * - `collapsible`: lower-priority planned work (without skipped stops/closures), off-segment, or informational notices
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
    const alertRoutes = Array.isArray(alert.routes) ? alert.routes.map((r) => String(r).toUpperCase()).filter(Boolean) : [];
    // Unknown/unscoped route list stays pinned rather than silently collapsed.
    if (alertRoutes.length === 0) {
      pinned.push(alert);
      continue;
    }
    const onLeg = activeRoutes.size === 0 || alertRoutes.some((r) => activeRoutes.has(r));
    const isPlanned = alert.planned === true || PLANNED_TYPES.test(`${alert.type || ""} ${alert.header || ""}`);
    if (onLeg && !isPlanned) pinned.push(alert);
    else collapsible.push(alert);
  }

  return { pinned, collapsible };
}

/**
 * Derive an honest fare descriptor without inventing unverified prices.
 * When `option.fare` exists, respects explicit `lirr_unpriced` / `mnr_unpriced` flags
 * so a priced LIRR/MNR ticket with `option.lirr === true` is still shown as known.
 *
 * @param {object} option
 * @param {number|null} [fallbackFare]
 * @returns {{ kind: "free"|"known"|"plus_lirr"|"plus_mnr"|"separate_ticket"|"unknown", amount: number|null }}
 */
export function describeOptionFare(option, fallbackFare = null) {
  if (!option) return { kind: "unknown", amount: null };
  const hasFareObj = Boolean(option.fare && typeof option.fare === "object");
  const total = hasFareObj && Number.isFinite(option.fare.total)
    ? option.fare.total
    : (Number.isFinite(fallbackFare) ? fallbackFare : null);

  const lirrUnpriced = hasFareObj ? Boolean(option.fare.lirr_unpriced) : Boolean(option.lirr);
  const mnrUnpriced = hasFareObj ? Boolean(option.fare.mnr_unpriced) : Boolean(option.mnr);
  const separateUnpriced = hasFareObj
    ? Boolean(option.fare.separate_ticket || option.fare.airtrain_unpriced || option.fare.ferry_unpriced || option.fare.nycferry_unpriced)
    : Boolean(option.airtrain || option.nyc_ferry);

  if (lirrUnpriced) return { kind: "plus_lirr", amount: total };
  if (mnrUnpriced) return { kind: "plus_mnr", amount: total };
  if (separateUnpriced) return { kind: "separate_ticket", amount: total };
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
 * Derive explicit accessibility grade aligned with `stepFreeNotes(result, option)` in trip.js.
 * Never promotes `option.step_free === true` into `"verified"`.
 *
 * @param {object} option
 * @param {object|null} [result]
 * @returns {"standard"|"verified"|"unverified"|"not_step_free"}
 */
export function describeAccessibility(option, result = null) {
  if (!result || !("step_free_status" in result) || !option) return "standard";
  const stations = option.accessibility?.stations || {};
  if ((stations.station_not_step_free || []).length > 0 || result.step_free_status === "not_step_free") {
    return "not_step_free";
  }
  const hasOutsideWalk = (option.legs || []).some((l) => l?.kind === "walk" && l.how === "outside");
  const hasEntranceGap = (stations.entrance_unverified || []).length > 0;
  const hasUncheckedElevator = (option.accessibility?.elevators || []).some((e) => e.outages_unknown);
  if (result.step_free_status === "verified" && !hasOutsideWalk && !hasEntranceGap && !hasUncheckedElevator && !(option.labels || []).includes("not_step_free")) {
    return "verified";
  }
  return "unverified";
}

/**
 * Summarize a trip option into consistent fields for comparison cards.
 * @param {object} option
 * @param {{ fallbackFare?: number|null, alerts?: Array<object>, result?: object|null, safetyNotes?: Array<object> }} [opts]
 */
export function summarizeRouteOption(option, { fallbackFare = null, alerts = [], result = null, safetyNotes = [] } = {}) {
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

  return {
    minutes: Number.isFinite(option?.minutes) ? option.minutes : (Number.isFinite(option?.total_min) ? option.total_min : null),
    walkMin,
    walkM,
    transfers,
    modes,
    legRoutes,
    fare: describeOptionFare(option, fallbackFare),
    freshness: describeFreshness(option),
    accessibility: describeAccessibility(option, result),
    safetyNotes: Array.isArray(safetyNotes) ? safetyNotes : [],
    alerts: partitionTripAlerts(alerts, legRoutes),
  };
}

/**
 * Assign non-mutating comparison badges across candidate options.
 * @param {Array<object>} options
 * @param {object|null} [result]
 * @returns {Array<Array<string>>} Parallel array of badge keys per option
 */
export function tagRouteOptions(options = [], result = null) {
  if (!Array.isArray(options) || options.length === 0) return [];
  const summaries = options.map((opt) => summarizeRouteOption(opt, { result }));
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
