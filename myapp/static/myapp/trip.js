// Trip planner pieces shared by the map and the home page (commute card):
// option cards ("42 min · departs in 2, 6 min"), the step-by-step view
// ("Board the 2 or 3 train … Exit at 96 St"), live departures and the arrivals board.
//   /api/trip/?from=&to=   ways to get there (see transit.py)
//   /api/arrivals/?station= next trains each way (see arrivals.py)

import { bullet, el, icon, isLirr, isMnr, isRail, routeText } from "./components.js";
import { severity } from "./geo.js";
import { duration, locale, t, tn } from "./i18n.js";
import { getJSON } from "./shell.js";
import "./i18n-lines.js"; // planned-work text, shared with the Lines pages
import "./i18n-nav.js"; // bus, ferry, fare and LIRR wording
import { ROUTING_RULES_VERSION, distanceText as unitDistance, exitLabel, isStreetWalk, showOnMap, walkDetails } from "./walk.js";
import { describeAccessibility, describeFreshness, describeOptionFare, normalizeMode, partitionTripAlerts } from "./route-cards.js";
import { nyClockText, nyParts } from "./ny-time.js";
import { departureStatusText } from "./departure-board.js";

const COMMUTE_KEY = "nyc-transit-commute";
const SHOWN_DEPARTURES = 2; // "Departs in 2, 6 min"
const ARRIVALS_SHOWN = 4; // per direction on a station page
const MS_PER_MIN = 60 * 1000;
const EXITS_SHOWN = 6; // the rest sit behind "Show all exits"
const EXIT_ICONS = { elevator: "accessibility", escalator: "move-up-right", ramp: "accessibility" };

export const NORTH = "N";
// Planning (especially "arrive by") can take a few seconds on a busy server; don't give up early.
const TRIP_TIMEOUT_MS = 35000;

// ---------- data ----------

export function planTrip({ from, to, lat, lon, prefer, stepFree, modes }) {
  const params = new URLSearchParams({ to });
  if (modes?.length) params.set("modes", modes.join(","));
  if (stepFree) params.set("step_free", "1");
  if (from) params.set("from", from);
  else { params.set("lat", lat); params.set("lon", lon); }
  if (prefer) params.set("prefer", prefer);
  return getJSON(`/api/trip/?${params}`, { timeout: TRIP_TIMEOUT_MS });
}

/** Plan between two places: {id, name} station, or {lat, lon, name} point (an address, or "my location"). */
// ---------- the last plans, kept on the device for when the connection drops ----------
const PLANS_KEY = "nyc-transit-saved-plans";
export const SAVED_PLAN_MAX_AGE_MS = 12 * 3600 * 1000; // older plans' times are no use
const SAVED_PLANS = 5;
const planKey = (from, to) => JSON.stringify([from?.id || [from?.lat, from?.lon], to?.id || [to?.lat, to?.lon]]);
const briefPlace = (p) => (p ? {
  ...(p.id ? { id: p.id } : {}),
  ...(!p.here && p.name ? { name: p.name } : {}),
  ...(p.here || p.savedHere ? { savedHere: true } : {}),
  ...(Number.isFinite(p.lat) && Number.isFinite(p.lon) ? { lat: p.lat, lon: p.lon } : {}),
} : null);

/** Keep a successful plan (the newest few, on this device only). */
export function savePlan(from, to, result, now = Date.now(), store = globalThis.localStorage) {
  try {
    const key = planKey(from, to);
    const plans = JSON.parse(store.getItem(PLANS_KEY) || "[]").filter((p) => p.key !== key && now - p.at < SAVED_PLAN_MAX_AGE_MS);
    plans.unshift({ key, at: now, from: briefPlace(from), to: briefPlace(to), result, rules: ROUTING_RULES_VERSION });
    store.setItem(PLANS_KEY, JSON.stringify(plans.slice(0, SAVED_PLANS)));
  } catch (_) { /* storage full or blocked: nothing to keep */ }
}

/** Mark a cached itinerary as an offline saved copy and strip stale live/realtime flags. */
export function markOfflineSavedPlan(result, savedAt) {
  if (!result) return null;
  const options = Array.isArray(result.options)
    ? result.options.map((opt) => ({
        ...opt,
        live: false,
        stale: true,
        legs: Array.isArray(opt.legs)
          ? opt.legs.map((leg) => ({ ...leg, live: false, realtime: false }))
          : opt.legs,
      }))
    : result.options;
  return { ...result, live: false, saved_at: savedAt, options };
}

/** Whether a saved plan may answer this search offline (A2-20): a step-free search takes only a plan that was
 * itself made step-free. A plan from an ordinary search, or an older save that doesn't say, may use stairs. */
export function savedPlanSuits(plan, { stepFree } = {}) {
  return !!plan && (!stepFree || plan.step_free_request === true);
}

/** Valid cached plans saved on this device under the current routing rules, newest first. */
export function savedPlans(now = Date.now(), store = globalThis.localStorage, filter = null) {
  try {
    const list = JSON.parse(store.getItem(PLANS_KEY) || "[]")
      .filter((p) => p && now - p.at < SAVED_PLAN_MAX_AGE_MS && p.result?.options?.length && p.rules === ROUTING_RULES_VERSION);
    return filter ? list.filter((p) => savedPlanSuits(p.result, filter)) : list;
  } catch (_) { return []; }
}

/** The plan kept for this exact trip key, marked with when it was made (`saved_at`), or null. */
export function savedPlan(from, to, now = Date.now(), store = globalThis.localStorage, filter = null) {
  try {
    const list = savedPlans(now, store);
    const hit = list.find((p) => p.key === planKey(from, to));
    if (!hit) return null;
    const plan = savedStepFree(markOfflineSavedPlan(hit.result, hit.at));
    return filter && !savedPlanSuits(plan, filter) ? null : plan;
  } catch (_) { return null; }
}

/** The routing choices kept in Navigation settings -> what /api/trip/ takes ({ avoid: [...], maxWalk }). */
export function routingPrefs(settings = {}) {
  const avoid = [["avoidBus", "bus"], ["avoidRail", "rail"], ["avoidFerry", "ferry"]].filter(([k]) => settings[k]).map(([, v]) => v);
  const maxWalk = Number(settings.maxWalk) > 0 ? Number(settings.maxWalk) : 0;
  return { avoid, maxWalk };
}

export function planBetween(start, end, { prefer, stepFree, modes, exclude, when, avoid, maxWalk } = {}) {
  const params = new URLSearchParams();
  if (start.id) params.set("from", start.id);
  else { params.set("lat", start.lat); params.set("lon", start.lon); if (start.name) params.set("from_name", start.name); }
  if (end.id) params.set("to", end.id);
  else { params.set("to_lat", end.lat); params.set("to_lon", end.lon); if (end.name) params.set("to_name", end.name); }
  if (prefer) params.set("prefer", prefer);
  if (stepFree) params.set("step_free", "1");
  if (modes?.length) params.set("modes", modes.join(","));
  if (exclude?.length) params.set("exclude", exclude.join(","));
  if (avoid?.length) params.set("avoid", avoid.join(","));
  if (maxWalk > 0) params.set("max_walk", String(Math.round(maxWalk)));
  if (when?.time && when.mode === "depart") params.set("depart", Math.round(when.time.getTime() / 1000));
  if (when?.time && when.mode === "arrive") params.set("arrive_by", Math.round(when.time.getTime() / 1000));
  return getJSON(`/api/trip/?${params}`, { timeout: TRIP_TIMEOUT_MS });
}

/** Live trains at a station. With `toId` (where you get off), trains that won't stop there say `stops_at: false` (CL-44).
 *  With `lines`, only those lines' trains, and the server's per-direction limit counts only trains that can make the ride (CL-45). */
export const getArrivals = (stationId, toId, lines) =>
  getJSON(`/api/arrivals/?station=${encodeURIComponent(stationId)}${toId ? `&to=${encodeURIComponent(toId)}` : ""}${lines?.length ? `&lines=${lines.map(encodeURIComponent).join(",")}` : ""}`);

/** Live trains for one ride: its boarding station, its stop and its lines, so no other train can crowd its own off the list. */
export const rideArrivals = (leg) => getArrivals(leg.from.id, leg.to?.id, [leg.route, ...(leg.also || [])].filter(Boolean));

/** Minutes until each train that can make this ride (its line or an "or" line, right direction). */
export function departuresFor(leg, arrivals) {
  if (leg?.mode === "shuttle") return []; // a shuttle bus (CL-38) has no live times; the line's trains aren't running there
  const routes = [leg.route, ...(leg.also || [])];
  // A train that skips your stop, turns short or takes another branch can't make this ride (CL-44).
  return (arrivals?.arrivals?.[leg.direction] || []).filter((a) => routes.includes(a.route) && a.stops_at !== false).map((a) => a.minutes);
}

/** Lines in this option that have a problem right now, and the active alerts about them. */
export function advisories(routes, alerts) {
  return (alerts || []).filter((a) => a.active && a.type !== "Station Notice" && a.routes.some((r) => routes.includes(r)));
}

const rideRoutes = (leg) => [leg.route, ...(leg.also || [])];
const optionRoutes = (option) => option.legs.filter((l) => l.kind === "ride").flatMap(rideRoutes);
export const firstRide = (option) => option.legs.find((l) => l.kind === "ride");

/** Minutes from leaving until boarding the first train (walking there, if any). */
function minutesToFirstRide(option) {
  let total = 0;
  for (const leg of option.legs) {
    if (leg.kind === "ride") break;
    total += leg.minutes;
  }
  return total;
}

/** The wait for the first train you can actually catch, or 0 when we don't know. */
/** True when some bus times in this option come from a stand-in week because the bundled MTA
 * bus schedule has run out (server: option.bus_schedule_outdated, CL-02). */
export const busScheduleOutdated = (option) =>
  !!option && !option.walk_only && (!!option.bus_schedule_outdated || (option.legs || []).some((l) => l.mode === "bus" && l.schedule_outdated));

export function firstWait(option, departures) {
  const reach = minutesToFirstRide(option);
  // a list of minutes; anything else counts as no departures known (it used to throw and hang /plan/)
  const catchable = (Array.isArray(departures) ? departures : []).filter((m) => Number.isFinite(m) && m >= reach);
  return catchable.length ? Math.max(0, Math.round(catchable[0] - reach)) : 0;
}

/** True when the trip came from the timetable: every leg has real clock times. */
export const isTimed = (option) => Number.isFinite(option?.leave_at);
const fromEpoch = (seconds) => new Date(seconds * 1000);
/** Minutes from now until `seconds` (epoch), never below zero. */
export const minutesUntil = (seconds, now = Date.now()) => Math.max(0, Math.round((seconds * 1000 - now) / MS_PER_MIN));

export const clockText = (date) => nyClockText(date, locale());

export function etaText(option, departures, now = new Date()) {
  if (isTimed(option)) return clockText(fromEpoch(option.arrive_at));
  const minutes = Math.round(option.minutes + firstWait(option, departures));
  return clockText(new Date(now.getTime() + minutes * MS_PER_MIN));
}

/** When you leave and arrive for "leave now", "depart at 9:00" or "arrive by 9:00". */
export function tripTimes(option, departures, when = { mode: "now" }) {
  if (isTimed(option)) return { leave: fromEpoch(option.leave_at), arrive: fromEpoch(option.arrive_at) };
  if (when.mode === "arrive" && when.time) {
    return { leave: new Date(when.time.getTime() - option.minutes * MS_PER_MIN), arrive: when.time };
  }
  const start = when.mode === "depart" && when.time ? when.time : new Date();
  const wait = when.mode === "depart" ? 0 : firstWait(option, departures);
  return { leave: start, arrive: new Date(start.getTime() + (option.minutes + wait) * MS_PER_MIN) };
}

export const LABELS = ["fastest", "fewest_transfers", "least_walking", "avoids_disruptions", "step_free"];

// Step-free grades from the server (myapp/accessibility.py, CL-12). Only "verified" is step-free.
export const STEP_FREE_VERIFIED = "verified";
const STATION_NOT_STEP_FREE = "station_not_step_free";
const ENTRANCE_UNVERIFIED = "entrance_unverified";

/** A saved step-free plan, as honest as it can be offline (QA3-18): its elevators were checked when it was made, not
 * now, so nothing in it may still read "Step-free". Any other plan comes back as it is. */
export function savedStepFree(result) {
  if (!result?.saved_at || !("step_free_status" in result)) return result;
  const unchecked = (grade) => (grade === STEP_FREE_VERIFIED ? "unverified" : grade);
  return {
    ...result,
    step_free_status: unchecked(result.step_free_status),
    elevator_outages_considered: false,
    options: (result.options || []).map((option) => (option.accessibility ? {
      ...option,
      labels: (option.labels || []).map((label) => (label === "step_free" ? "step_free_unverified" : label)),
      accessibility: {
        ...option.accessibility,
        status: unchecked(option.accessibility.status),
        elevators: (option.accessibility.elevators || []).map((elevator) => ({ ...elevator, outages_unknown: true })),
      },
    } : option)),
  };
}

/**
 * The step-free warnings to show above a chosen option, as [{ key, text }] (most serious first).
 * Empty unless the trip was planned step-free. The outage-feed warning (a11y.outagesUnknown) is
 * shown separately, once per answer.
 */
export function stepFreeNotes(result, option) {
  if (!result || !("step_free_status" in result) || !option) return [];
  // The street walks come from a router whose foot profile uses steps (BUG-32; D-008 would fix it).
  const streetSteps = { key: "a11y.streetWalkSteps", text: t("a11y.streetWalkSteps") };
  if (option.walk_only) return [streetSteps];
  const notes = [];
  const grade = option.accessibility || {};
  const names = (reason) => (grade.stations?.[reason] || []).join(", ");
  if (result.step_free_status !== STEP_FREE_VERIFIED) notes.push({ key: "a11y.noVerified", text: t("a11y.noVerified") });
  if (names(STATION_NOT_STEP_FREE)) notes.push({ key: "a11y.stationNotStepFree", text: t("a11y.stationNotStepFree", { stations: names(STATION_NOT_STEP_FREE) }) });
  if (names(ENTRANCE_UNVERIFIED)) notes.push({ key: "a11y.entranceUnverified", text: t("a11y.entranceUnverified", { stations: names(ENTRANCE_UNVERIFIED) }) });
  // The server never lists an elevator at a station that is blocked; if outages weren't checked it flags each one.
  (grade.elevators || []).forEach((e) => {
    const key = e.outages_unknown ? "a11y.elevatorAtUnchecked" : "a11y.elevatorAt";
    notes.push({ key, text: t(key, { station: e.station, places: e.at.join("; ") }) });
  });
  if ((option.legs || []).some((leg) => isStreetWalk(leg) || (leg?.kind === "walk" && leg.how === "outside"))) notes.push(streetSteps);
  return notes;
}

export function distanceText(meters) {
  return meters >= 1000 ? t("trip.km", { km: (meters / 1000).toFixed(1) }) : t("trip.m", { m: Math.round(meters / 10) * 10 });
}

export const fareText = (dollars) => new Intl.NumberFormat(locale(), { style: "currency", currency: "USD" }).format(dollars);

export function departText(departures, reach = 0) {
  const catchable = (departures || []).filter((m) => m >= reach).slice(0, SHOWN_DEPARTURES);
  if (!catchable.length) return "";
  return catchable[0] === 0 && catchable.length === 1 ? t("trip.departsNow") : t("trip.departsIn", { min: catchable.join(", ") });
}

// ---------- saved commute (this browser only) ----------

export const COMMUTE_EVENING_HOUR = 12; // from noon the commute card shows the trip back

const validCommuteEndpoint = (point) =>
  Boolean(point && typeof point.id === "string" && point.id.trim() && typeof point.name === "string" && point.name.trim());

const normalizeCommuteEndpoint = (point) => ({
  id: point.id.trim(),
  name: point.name.trim(),
  ...(Number.isFinite(point.lat) && Number.isFinite(point.lon) ? { lat: point.lat, lon: point.lon } : {}),
});

/** Which way the saved commute runs now: out in the morning, back from noon; `flipped` swaps it. */
export function commuteDirection(saved, now = new Date(), flipped = false) {
  if (!saved?.from || !saved?.to) return null;
  const back = (nyParts(now).hour >= COMMUTE_EVENING_HOUR) !== flipped;
  return back ? { from: saved.to, to: saved.from, back } : { from: saved.from, to: saved.to, back };
}

export function loadCommute() {
  try {
    const raw = JSON.parse(localStorage.getItem(COMMUTE_KEY));
    if (!validCommuteEndpoint(raw?.from) || !validCommuteEndpoint(raw?.to)) return null;
    const from = normalizeCommuteEndpoint(raw.from);
    const to = normalizeCommuteEndpoint(raw.to);
    return from.id === to.id ? null : { from, to };
  } catch (_) { return null; }
}

export function saveCommute(from, to) {
  if (!validCommuteEndpoint(from) || !validCommuteEndpoint(to)) return false;
  const normFrom = normalizeCommuteEndpoint(from);
  const normTo = normalizeCommuteEndpoint(to);
  if (normFrom.id === normTo.id) return false;
  try { localStorage.setItem(COMMUTE_KEY, JSON.stringify({ from: normFrom, to: normTo })); return true; } catch (_) { return false; }
}

export function clearCommute() {
  try { localStorage.removeItem(COMMUTE_KEY); } catch (_) {}
}

/** Return any saved commute endpoints missing from the loaded station list. */
export function missingCommuteStations(saved, stations) {
  if (!Array.isArray(stations) || !stations.length) return [];
  if (!validCommuteEndpoint(saved?.from) || !validCommuteEndpoint(saved?.to)) return [];
  const byId = new Map(stations.map((s) => [s.id, s]));
  return [saved.from, saved.to].filter((point) => !byId.has(point.id));
}

// ---------- pieces ----------

/** Fill a sentence like "Board the {line} train" with the line bullets where {line} is. */
function withLines(key, routes, statuses, tag = "span", className = null) {
  const node = el(tag, className);
  const [before, after = ""] = t(key).split("{line}");
  node.append(document.createTextNode(before));
  routes.forEach((r, i) => {
    if (i) node.append(` ${t("trip.or")} `);
    node.append(lineBadge(r, statuses));
  });
  node.append(document.createTextNode(after));
  return node;
}

/** A line bullet with a warning badge when the line has a problem. */
export function lineBadge(route, statuses) {
  const wrap = el("span", "trip-bullet");
  wrap.append(bullet(route));
  const kind = severity(statuses?.[route]?.status);
  if (kind !== "good" && kind !== "info") {
    const badge = el("span", `trip-warn ${kind}`);
    badge.append(icon("triangle-alert"));
    wrap.append(badge);
  }
  return wrap;
}

function walkChip(minutes) {
  const chip = el("span", "walk-chip");
  chip.append(icon("footprints"), document.createTextNode(t("trip.min", { min: Math.round(minutes) })));
  return chip;
}

/** 🚶 2 min ▸ (2)(3) ▸ (1) ▸ 🚶 6 min */
export function legChips(option, statuses) {
  const row = el("div", "trip-chips");
  const parts = [];
  for (const leg of option.legs) {
    if (leg.how === "airtrain") parts.push(el("span", "trip-ride-chip airtrain-chip", "AirTrain")); // airtrain.py
    if (leg.kind === "walk" && !leg.transfer && leg.minutes >= 1) parts.push(walkChip(leg.minutes));
    if (leg.kind === "ride") {
      const group = el("span", "trip-ride-chip");
      rideRoutes(leg).forEach((r) => group.append(lineBadge(r, statuses)));
      parts.push(group);
    }
  }
  parts.forEach((part, i) => {
    if (i) row.append(el("span", "trip-arrow", "▸"));
    row.append(part);
  });
  return row;
}

/** "Leave now", "Leave in 4 min" or "Leave at 8:41". */
export function leaveText(option, now = Date.now()) {
  const minutes = minutesUntil(option.leave_at, now);
  if (option.legs[0]?.kind === "ride") {
    // Starting at a station: what matters is when the train comes.
    if (minutes <= 30) return minutes === 0 ? t("journey.trainNow") : t("journey.trainIn", { min: minutes });
    return t("trip.trainAt", { time: clockText(fromEpoch(option.leave_at)) });
  }
  if (option.leave_at * 1000 < now + 30 * 1000) return t("trip.leaveNowShort");
  return minutes <= 30 ? t("trip.leaveIn", { min: minutes }) : t("trip.leaveAt", { time: clockText(fromEpoch(option.leave_at)) });
}

/** True when a trip rides a bus or the ferry, so "no live prediction for these trains" would be wrong. */
export const notOnlyTrains = (option) => option.legs.some((l) => l.kind === "ride" && (l.mode === "bus" || l.mode === "ferry" || l.mode === "nycferry" || l.mode === "shuttle"));

/** A small "Live" or "Scheduled" tag: where the first train's time comes from. */
export function sourceTag(option) {
  const ride = firstRide(option);
  const live = Boolean(ride?.live);
  const outdatedBus = !live && ride?.mode === "bus" && Boolean(ride.schedule_outdated);
  const tag = el("p", `source-tag ${live ? "live" : "scheduled"}`);
  tag.append(el("span", "source-dot"), document.createTextNode(live
    ? t("trip.liveTrain", { time: clockText(fromEpoch(ride.depart)) })
    : outdatedBus ? t("bus.atEstimated", { time: clockText(fromEpoch(ride.depart)) })
    : ride?.mode === "bus" || ride?.mode === "ferry" || ride?.mode === "nycferry" || ride?.mode === "shuttle" ? t(`${ride.mode}.at`, { time: clockText(fromEpoch(ride.depart)) })
      : t("trip.scheduledTrain", { time: clockText(fromEpoch(ride?.depart ?? option.leave_at)) })));
  tag.title = t(outdatedBus ? "bus.outdatedNote" : live ? "trip.liveHelp" : "trip.scheduledHelp");
  return tag;
}

/** "Q36 bus → F train", "LIRR → C train", "Staten Island Ferry": the rides in words, with what each costs. */
export function routeWords(option) {
  return option.legs.filter((l) => l.kind === "ride").map((l) => {
    const name = l.mode === "bus" ? t("mode.bus", { route: l.route })
      : l.mode === "shuttle" ? t("shuttle.name", { route: l.route })
      : l.mode === "ferry" ? t("ferry.name")
        : l.mode === "nycferry" ? t("nycferry.name", { route: l.route_name || l.route })
        : isLirr(l.route) ? t("mode.lirr")
        : isMnr(l.route) ? t("mode.mnr")
          : t("mode.train", { route: l.route });
    return Number.isFinite(l.fare_paid) ? `${name} (${l.fare_paid === 0 ? t("fare.free") : fareText(l.fare_paid)})` : name;
  }).join(" → ");
}

/** One way to get there, as a compact card: how long, what it costs, the sequence of rides, and
 *  when to leave. The whole card opens the trip; "Details" reveals the rest without leaving the list. */
const MODE_PILL_KEY = {
  subway: "mode.subway",
  bus: "pill.bus", // not "mode.bus": that one is "{route} bus" in the ride summary (BUG-64)
  shuttle: "mode.shuttle",
  ferry: "mode.ferry",
  nyc_ferry: "mode.nycFerry",
  citibike: "mode.citibike",
};
const MODE_PROPER_NOUN = {
  lirr: "LIRR",
  mnr: "MNR",
  airtrain: "AirTrain",
  path: "PATH",
};

export function optionCard(option, { statuses, alerts, departures, fare, onOpen, best, when = { mode: "now" }, result = null }) {
  const labels = option.labels || [];
  const card = el("article", `trip-option route-card${labels.includes("fastest") || best ? " best" : ""}`);
  const open = el("button", "trip-option-open");
  open.type = "button";
  const timed = isTimed(option);
  const live = when.mode === "now" && !timed;

  const top = el("div", "trip-option-top");
  const head = el("span", "trip-option-head");
  head.append(el("strong", "trip-minutes", duration(option.minutes + (live ? firstWait(option, departures) : 0))));
  labels.forEach((label) => head.append(el("span", `trip-tag ${label}`, t(`trip.label.${label}`))));
  if (!labels.length && best) head.append(el("span", "trip-tag fastest", t("trip.fastest")));
  if (option.over_max_walk) head.append(el("span", "trip-tag over_walk", t("trip.label.over_walk")));
  const fareDesc = describeOptionFare(option, fare);
  const fareLabel = fareDesc.kind === "free" ? t("fare.free")
    : fareDesc.kind === "plus_lirr" ? t("trip.plusLirr", { fare: fareText(fareDesc.amount) })
    : fareDesc.kind === "plus_mnr" ? t("trip.plusMnr", { fare: fareText(fareDesc.amount) })
    : fareDesc.kind === "separate_ticket"
      ? (fareDesc.amount == null ? t("trip.ticketSeparate") : t("trip.plusTicket", { fare: fareText(fareDesc.amount) }))
    : fareDesc.kind === "known" ? fareText(fareDesc.amount)
    : "";
  if (fareLabel) top.append(head, el("span", "trip-fare", fareLabel));
  else top.append(head);
  open.append(top, legChips(option, statuses));

  const times = tripTimes(option, departures, when);
  const when_ = el("p", "trip-when-line");
  if (timed) {
    const tag = sourceTag(option); // "Live · train at 10:41" / "Scheduled · ..."
    when_.append(...tag.childNodes);
    when_.classList.add(tag.classList.contains("live") ? "live" : "scheduled");
    when_.title = tag.title;
  } else {
    const leaving = live ? departText(departures, minutesToFirstRide(option)) : when.mode === "arrive" ? t("trip.leaveBy", { time: clockText(times.leave) }) : "";
    if (leaving) when_.append(document.createTextNode(leaving));
  }
  const eta = el("span", "trip-eta", t("trip.eta", { time: clockText(times.arrive) }));
  if (when_.childNodes.length) when_.append(el("span", "trip-sep", "·"));
  when_.append(eta);
  open.append(when_);

  const rideModes = [...new Set((option.legs || []).filter((l) => l.kind === "ride" || (l.mode && l.mode !== "walk")).map(normalizeMode))];
  const showModePills = rideModes.some((m) => m !== "subway") || rideModes.length > 1;
  const freshness = !option.walk_only && when.mode === "now" ? describeFreshness(option) : null;
  const a11yGrade = describeAccessibility(option, result);
  if (showModePills || freshness || a11yGrade === "not_step_free" || a11yGrade === "unverified") {
    const badges = el("div", "route-card-badges");
    if (showModePills) {
      rideModes.forEach((mode) => {
        const label = MODE_PROPER_NOUN[mode] || (MODE_PILL_KEY[mode] ? t(MODE_PILL_KEY[mode]) : mode);
        const pill = el("span", "mode-pill", label);
        pill.dataset.mode = mode;
        badges.append(pill);
      });
    }
    if (freshness) {
      const freshLabel = freshness === "live" ? t("preview.live")
        : freshness === "outdated" ? t("bus.outdated")
        : freshness === "stale" ? t("freshness.stale")
        : freshness === "mixed" ? t("freshness.mixed")
        : t("preview.scheduled");
      const fb = el("span", "freshness-badge", freshLabel);
      fb.dataset.freshness = freshness;
      badges.append(fb);
    }
    if (a11yGrade === "not_step_free") {
      badges.append(el("span", "trip-flag bad", t("trip.notStepFree")));
    } else if (a11yGrade === "unverified") {
      const outagesUnknown = (option.accessibility?.elevators || []).some((e) => e.outages_unknown);
      badges.append(el("span", "trip-flag planned", t(outagesUnknown ? "a11y.badgeOutagesUnknown" : "a11y.badgeUnverified")));
    }
    open.append(badges);
  }
  card.append(open);

  // Safety-critical & active-leg alerts stay pinned; lower-priority/informational alerts collapse behind "Details".
  const notes = advisories(optionRoutes(option), alerts);
  const { pinned, collapsible } = partitionTripAlerts(notes, optionRoutes(option));
  const flags = el("div", "trip-flags");
  if (pinned.length) {
    const line = el("span", "trip-flag is-alert");
    line.append(icon("triangle-alert"), document.createTextNode(tn("trip.advisories", pinned.length)));
    flags.append(line);
  }
  if (option.disrupted_stops) {
    const line = el("span", "trip-flag bad");
    line.append(icon("triangle-alert"), document.createTextNode(t("trip.disruptedStops")));
    flags.append(line);
  }
  if (busScheduleOutdated(option) && (freshness !== "outdated" || !isTimed(option))) {
    const line = el("span", "trip-flag planned");
    line.append(icon("clock"), document.createTextNode(t("bus.outdated")));
    line.title = t("bus.outdatedNote");
    flags.append(line);
  }
  if (option.planned_work?.length) {
    const line = el("span", "trip-flag planned");
    line.append(icon("calendar"), document.createTextNode(tn("trip.plannedWork", option.planned_work.length)));
    line.title = option.planned_work.map((w) => w.header).join("\n");
    flags.append(line);
  }
  const more = el("div", "trip-option-more");
  more.id = `trip-more-${Math.random().toString(36).slice(2, 9)}`;
  more.hidden = true;
  more.append(el("p", "trip-route-words", routeWords(option)));
  const facts = [];
  if (option.transfers) facts.push(tn("trip.transfers", option.transfers));
  if (option.stops) facts.push(tn("trip.stops", option.stops));
  if (option.walk_m) facts.push(t("trip.walkDistance", { distance: distanceText(option.walk_m) }));
  if (facts.length) more.append(el("p", "trip-more", facts.join(" · ")));
  if (busScheduleOutdated(option)) more.append(el("p", "trip-more-alert", t("bus.outdatedNote")));
  collapsible.forEach((a) => {
    const n = el("p", "trip-more-alert");
    n.append(routeText(a.header));
    more.append(n);
  });
  const toggle = el("button", "trip-details-toggle");
  toggle.type = "button";
  toggle.setAttribute("aria-expanded", "false");
  toggle.setAttribute("aria-controls", more.id);
  toggle.append(el("span", null, t("trip.details")), icon("chevron-down"));
  toggle.addEventListener("click", (event) => {
    event.stopPropagation();
    const opened = toggle.getAttribute("aria-expanded") !== "true";
    toggle.setAttribute("aria-expanded", String(opened));
    more.hidden = !opened;
  });
  flags.append(toggle);
  if (pinned.length) {
    const pinnedBox = el("div", "route-alerts-pinned");
    pinned.forEach((a) => {
      const n = el("p", "trip-more-alert");
      n.append(icon("triangle-alert"), routeText(a.header));
      pinnedBox.append(n);
    });
    card.append(flags, pinnedBox, more);
  } else {
    card.append(flags, more);
  }
  open.addEventListener("click", onOpen);
  return card;
}

/** The planned work in effect on a trip's lines, as an open-able list (trip details). */
export function plannedWorkBox(option) {
  const work = option?.planned_work || [];
  if (!work.length) return null;
  const box = el("details", "trip-advisories trip-planned-work");
  const summary = el("summary");
  summary.append(icon("calendar"), document.createTextNode(tn("trip.plannedWork", work.length)));
  box.append(summary);
  if (work.some((w) => w.affects === "your_stops")) box.open = true; // it's about your ride: don't hide it
  work.forEach((w) => {
    const p = el("p", w.affects ? `impact-${w.affects}` : null);
    if (w.affects) p.append(el("strong", "impact", `${t(`impact.${w.affects}`)}: `));
    p.append(routeText(w.header));
    box.append(p);
  });
  return box;
}

function advisoryBox(routes, alerts) {
  const notes = advisories(routes, alerts);
  if (!notes.length) return null;
  const { pinned, collapsible } = partitionTripAlerts(notes, routes);
  if (!collapsible.length) {
    const box = el("div", "trip-advisories route-alerts-pinned");
    pinned.forEach((a) => {
      const p = el("p");
      p.append(icon("triangle-alert"), routeText(a.header));
      box.append(p);
    });
    return box;
  }
  const wrap = el("div", "route-alerts-pinned");
  pinned.forEach((a) => {
    const p = el("p", "trip-advisories");
    p.append(icon("triangle-alert"), routeText(a.header));
    wrap.append(p);
  });
  const box = el("details", "trip-advisories");
  const summary = el("summary");
  summary.append(icon("triangle-alert"), document.createTextNode(tn("trip.advisories", collapsible.length)));
  box.append(summary);
  collapsible.forEach((a) => {
    const p = el("p");
    p.append(routeText(a.header));
    box.append(p);
  });
  wrap.append(box);
  return wrap;
}

function stopsTimeline(leg, nextRide, statuses) {
  const list = el("ol", "trip-stops");
  const middle = leg.stops.slice(1, -1);
  const row = (stop, cls) => {
    const li = el("li", cls);
    if (stop.id) {
      const link = el("a", null, stop.name);
      link.href = `/station/${encodeURIComponent(stop.id)}/`;
      li.append(link);
    } else li.append(el("span", null, stop.name)); // a bus stop
    if (Number.isFinite(stop.time)) li.append(el("span", "meta", clockText(fromEpoch(stop.time))));
    else if (stop.min) li.append(el("span", "meta", t("trip.min", { min: Math.round(stop.min) })));
    return li;
  };
  list.style.setProperty("--line", getComputedStyle(document.documentElement).getPropertyValue("--ink"));
  list.append(row(leg.stops[0], "end"));
  const hidden = middle.map((s) => row(s, "mid"));
  if (middle.length) {
    const toggle = el("li", "toggle");
    const button = el("button", "text-btn", tn("trip.showStops", middle.length));
    button.type = "button";
    button.setAttribute("aria-expanded", "false");
    button.addEventListener("click", () => {
      const open = button.getAttribute("aria-expanded") !== "true";
      button.setAttribute("aria-expanded", String(open));
      button.textContent = open ? t("trip.hideStops") : tn("trip.showStops", middle.length);
      hidden.forEach((li) => { li.hidden = !open; });
    });
    toggle.append(button);
    list.append(toggle);
    hidden.forEach((li) => { li.hidden = true; list.append(li); });
  }
  const last = row(leg.stops[leg.stops.length - 1], "end");
  if (nextRide) last.append(withLines("trip.transferTo", rideRoutes(nextRide), statuses, "p", "meta"));
  list.append(last);
  return list;
}

const boardTitle = (leg, statuses) => (leg.mode === "ferry" ? el("h3", "trip-step-title", t("ferry.board"))
  : leg.mode === "nycferry" ? el("h3", "trip-step-title", t("nycferry.board", { route: leg.route_name || leg.route }))
  : leg.mode === "shuttle" ? withLines("shuttle.board", [leg.route], statuses, "h3", "trip-step-title")
  : withLines(leg.mode === "bus" ? "bus.board" : "trip.board", rideRoutes(leg), statuses, "h3", "trip-step-title"));

/** "The 2 runs express here: it skips 12 stations (1 stops at every one)" / "Local: ...", from the
 * published stopping patterns (transit.service_type). Nothing when the data doesn't say, or when the
 * step offers several lines (the other ones may not run the same way). */
export function serviceText(leg) {
  const s = leg?.service;
  if (!s || (leg.mode && leg.mode !== "subway")) return "";
  if (s.type === "express") {
    const local = (s.local || []).filter((r) => r !== leg.route).join(", ");
    return local ? t("svc.expressLocal", { line: leg.route, n: s.skips, local }) : t("svc.express", { line: leg.route, n: s.skips });
  }
  return s.type === "local" && !(leg.also || []).length ? t("svc.local") : "";
}

/** The full step-by-step view for one option. `departures` = {legIndex: [minutes]}. */
export function optionSteps(option, { statuses, alerts, departures = {}, fare, when = { mode: "now" } }) {
  const steps = el("ol", "trip-steps");
  let elapsed = 0;
  let rides = 0;
  const firstLeaving = departures[option.legs.indexOf(firstRide(option))];
  const wait = firstWait(option, firstLeaving);
  option.legs.forEach((leg, i) => {
    const step = el("li", `trip-step ${leg.kind}${leg.mode ? ` mode-${leg.mode}` : ""}`);
    step.dataset.leg = String(i);
    const mark = el("span", "trip-step-icon");
    const body = el("div", "trip-step-body");
    if (leg.kind === "transfer") {
      // Changing trains in the same station: same platform, or the other side.
      const next = option.legs.slice(i + 1).find((l) => l.kind === "ride");
      mark.append(icon("arrow-down-up"));
      if (next) body.append(withLines(next.mode === "bus" ? "bus.changeTo" : next.mode === "shuttle" ? "shuttle.changeTo" : "trip.changeTo", rideRoutes(next), statuses, "h3", "trip-step-title"));
      const how = leg.how === "bus_stop" ? t("bus.waitHere", { place: leg.at?.name || "" })
        : leg.how === "ferry_landing" ? t("nycferry.waitHere", { place: leg.at?.name || "" })
        : leg.how === "shuttle_stop" ? t("shuttle.waitHere", { place: leg.at?.name || "" })
        : leg.how === "from_shuttle" ? t("shuttle.enter", { place: leg.at?.name || "" })
        : leg.how === "same_platform"
          ? t("trip.howSame")
          : t("trip.howOther", { place: next?.toward?.[0] || "" });
      body.append(el("p", "trip-how", how), el("p", "meta", isTimed(option)
        ? t("trip.waitMin", { min: Math.round(leg.minutes) }) : t("trip.aboutMin", { min: duration(leg.minutes) })));
      elapsed += leg.minutes;
    } else if (leg.how === "airtrain") {
      // The street walk to or from the JFK terminals is really the AirTrain: no published ride time (airtrain.py)
      mark.append(icon("train-front"));
      const a = leg.airtrain || {};
      const every = a.every_min || [];
      body.append(el("h3", "trip-step-title", leg.to?.id ? t("airtrain.stepFrom", { place: leg.to.name }) : t("airtrain.stepTo")));
      body.append(el("p", "trip-how", t("airtrain.stepHow", { min: every[0], max: every[1], allow: Math.round(leg.minutes) })));
      if (Number.isFinite(a.fare)) body.append(el("p", "meta", fareText(a.fare)));
      elapsed += leg.minutes;
    } else if (leg.kind === "walk") {
      mark.append(icon("footprints"));
      const inside = leg.how === "inside";
      const outside = leg.how === "outside";
      body.append(el("h3", "trip-step-title", t(inside ? "trip.walkInside" : outside ? "trip.walkOutside" : "trip.walkTo", { place: leg.to.name })));
      const minutes = Math.round(leg.minutes);
      body.append(el(inside || outside ? "p" : "p", inside || outside ? "trip-how" : "meta",
        inside ? t("trip.howInside", { min: minutes })
          : outside ? t(leg.transfer ? "trip.howOutside" : "trip.howOutsideEnd", { min: minutes })
          : t("map.walk", { min: minutes })));
      // The walk on the app's own map: entrance/exit, a small map of the route, turn-by-turn and
      // "Start navigation" from this step (walks between two stations stay text only).
      if (isStreetWalk(leg)) body.append(walkDetails(leg, { legIndex: i, map: true }));
      elapsed += leg.minutes;
    } else {
      const next = option.legs.slice(i + 1).find((l) => l.kind === "ride");
      mark.append(bullet(leg.route));
      body.append(boardTitle(leg, statuses));
      body.append(el("p", "meta", t("trip.toward", { place: leg.toward.join(` ${t("trip.or")} `) })));
      const service = serviceText(leg);
      if (service) body.append(el("p", `trip-how trip-service ${leg.service.type}`, service));
      if (leg.mode === "bus") {
        const stop = el("p", "trip-how bus-stop-line");
        stop.append(icon("map-pin"), document.createTextNode(leg.heading
          ? t("bus.stopSide", { place: leg.from.name, side: t(`bus.side.${leg.heading}`) })
          : t("bus.stop", { place: leg.from.name })));
        body.append(stop);
      }
      const subwayRidesBefore = option.legs.slice(0, i).some((l) => l.kind === "ride" && !isRail(l.route));
      // What you pay boarding this ride: the fare, nothing (free transfer), or an express step-up.
      const paid = leg.fare_paid;
      if (leg.mode === "ferry") body.append(el("p", "meta", t("ferry.typical")));
      if (leg.mode === "nycferry") body.append(el("p", "meta", t("nycferry.scheduled")));
      if (leg.mode === "shuttle") body.append(el("p", "trip-how shuttle-how", t("shuttle.how", { min: leg.every_min || "" })));
      const fareLine = leg.mode === "ferry" ? t("ferry.free")
        : leg.mode === "nycferry" ? (paid === 0 ? t("nycferry.sameTicket") : Number.isFinite(paid) ? t("nycferry.ticket", { fare: fareText(paid) }) : t("nycferry.unpriced"))
        : leg.mode === "shuttle" ? t("shuttle.free")
        : leg.after_shuttle && paid === 0 ? t("shuttle.reentry") // D-014: free re-entry not confirmed by the MTA
        : leg.sir_free ? t("sir.free")
        : isMnr(leg.route) ? (paid === 0 ? t("mnr.sameTicket")
          : Number.isFinite(paid) ? t(leg.mnr_period === "any" ? "mnr.intermediate" : `mnr.cityTicket.${leg.mnr_period === "peak" ? "peak" : "offPeak"}`, { fare: fareText(paid) })
            : t("trip.mnrTicket"))
        : isLirr(leg.route) ? (Number.isFinite(paid) ? t(`lirr.cityTicket.${leg.lirr_period === "peak" ? "peak" : "offPeak"}`, { fare: fareText(paid) }) : t("trip.lirrTicket"))
        : paid === 0 ? t("trip.freeTransfer")
          : Number.isFinite(paid) && i > 0 && option.legs.slice(0, i).some((l) => l.kind === "ride" && l.fare_paid > 0) && paid < 7.25 && leg.mode === "bus" && /^(BM|BxM|QM|SIM|X)\d/.test(leg.route)
            ? t("fare.stepUp", { fare: fareText(paid) })
            : Number.isFinite(paid) && option.legs.slice(0, i).some((l) => l.kind === "ride" && l.fare_paid > 0) ? t("fare.newFare", { fare: fareText(paid) })
              : leg.mode === "bus" ? t("bus.fare", { fare: fareText(Number.isFinite(paid) ? paid : fare) })
                : t("trip.fare", { fare: fareText(Number.isFinite(paid) ? paid : fare) });
      body.append(el("p", "meta", fareLine));
      const box = advisoryBox(rideRoutes(leg), alerts);
      if (box) body.append(box);
      const work = plannedWorkBox({ planned_work: (option.planned_work || []).filter((w) => w.routes.includes(leg.route)) });
      if (work) body.append(work);
      const leaving = when.mode === "now" && !isTimed(option) ? departText(departures[i], rides ? elapsed + wait : elapsed) : "";
      if (isTimed(option) && Number.isFinite(leg.depart)) {
        const at = el("p", `trip-live ${leg.live ? "live" : "scheduled"}`);
        at.append(icon("clock"), document.createTextNode(t(leg.mode === "bus" ? (leg.schedule_outdated ? "bus.atEstimated" : "bus.at") : leg.mode === "ferry" ? "ferry.at" : leg.mode === "nycferry" ? "nycferry.at" : leg.mode === "shuttle" ? "shuttle.at" : leg.live ? "trip.trainAtLive" : "trip.trainAt", { time: clockText(fromEpoch(leg.depart)) })));
        body.append(at);
      }
      if (leg.mode === "bus" && Array.isArray(departures[i]) && departures[i].length) {
        const bus = el("p", "trip-live live");
        bus.append(icon("clock"), document.createTextNode(t("bus.live", { list: departures[i].map((m) => (m <= 0 ? t("bus.now") : `${m}`)).join(", ") })));
        body.append(bus);
      }
      if (leaving) {
        const live = el("p", "trip-live");
        live.append(icon("clock"), document.createTextNode(rides ? t("trip.nextThere", { text: leaving }) : leaving));
        body.append(live);
      }
      const exit = el("div", "trip-exit");
      const exitTitle = el("h3", "trip-step-title");
      exitTitle.append(icon("log-out"), document.createTextNode(t(leg.mode === "bus" ? "bus.getOff" : "trip.exitAt", { place: leg.to.name })));
      exit.append(exitTitle);
      if (leg.stops.length > 2) exit.append(el("p", "meta", t("trip.after", { place: leg.stops[leg.stops.length - 2].name })));
      exit.append(stopsTimeline(leg, next, statuses));
      body.append(exit);
      elapsed += leg.minutes;
      rides += 1;
    }
    step.append(mark, body);
    steps.append(step);
  });
  const arrive = el("li", "trip-step arrive");
  const mark = el("span", "trip-step-icon");
  mark.append(icon("map-pin"));
  const body = el("div", "trip-step-body");
  const lastLeg = option.legs[option.legs.length - 1];
  body.append(el("h3", "trip-step-title", t("trip.arrive", { place: lastLeg.to?.name || "" })));
  body.append(el("p", "meta", t("trip.eta", { time: clockText(tripTimes(option, firstLeaving, when).arrive) })));
  if (isTimed(option)) body.append(el("p", "meta source-note", t(option.live ? "trip.basisLive" : notOnlyTrains(option) ? "trip.basisPublished" : "trip.basisScheduled")));
  if (option.exits?.length) body.append(exitList(option.exits, lastLeg.to?.name || ""));
  arrive.append(mark, body);
  steps.append(arrive);
  return steps;
}

/** "Which exit": each way up to the street, with its corner and whether it has an elevator. */
export function exitList(exits, place, open = true) {
  const box = el("details", "exits");
  box.open = open;
  const summary = el("summary");
  summary.append(icon("log-out"), document.createTextNode(t("exit.title", { place, n: exits.length })));
  box.append(summary);
  const list = el("ul", "exit-list");
  exits.forEach((exit, i) => {
    const li = el("li", exit.kind === "elevator" ? "elevator" : "");
    li.hidden = i >= EXITS_SHOWN;
    const link = el("button", "exit-item");
    link.type = "button";
    // Looks like the link it replaced on every page (the station page doesn't load nav.css).
    Object.assign(link.style, { width: "100%", border: "0", background: "none", font: "inherit", textAlign: "left", cursor: "pointer" });
    link.addEventListener("click", () => showOnMap({ lat: exit.lat, lon: exit.lon, label: exitLabel(exit) }));
    link.append(icon(EXIT_ICONS[exit.kind] || "log-out"));
    const text = el("span");
    text.append(el("strong", null, exit.streets ? t("exit.corner", { corner: exit.corner, streets: exit.streets }) : t("exit.side", { corner: exit.corner })));
    text.append(el("span", "meta", t(`exit.kind.${exit.kind}`)));
    link.append(text);
    li.append(link);
    list.append(li);
  });
  box.append(list);
  if (exits.length > EXITS_SHOWN) {
    const more = el("button", "text-btn", t("exit.showAll", { n: exits.length }));
    more.type = "button";
    more.addEventListener("click", () => { list.querySelectorAll("li").forEach((li) => { li.hidden = false; }); more.remove(); });
    box.append(more);
  }
  box.append(el("p", "meta exit-note", t("exit.note")));
  return box;
}

/** Live departures for every ride in an option: {legIndex: [minutes]}. Failures just leave gaps. */
export async function loadDepartures(option, { busOnly = false } = {}) {
  const result = {};
  await Promise.all(option.legs.map(async (leg, i) => {
    if (leg.kind === "ride" && leg.mode === "bus" && leg.from?.bus_stop) {
      // Live bus times (MTA Bus Time, when the server has a key); otherwise the schedule stays.
      try {
        const live = await getJSON(`/api/bus-arrivals/?stop=${encodeURIComponent(leg.from.bus_stop)}&route=${encodeURIComponent(leg.route)}`, { timeout: 8000, retries: 0 });
        if (live.live) result[i] = live.minutes;
      } catch (_) { /* no live bus times */ }
      return;
    }
    if (busOnly || leg.kind !== "ride" || !leg.from?.id) return;
    try { result[i] = departuresFor(leg, await rideArrivals(leg)); } catch (_) { /* no live data */ }
  }));
  return result;
}

// ---------- station page: arrivals board ----------

/** Next trains each way: "(A) Inwood-207 St · 3 min". */
export function arrivalsBoard(data, statuses) {
  const box = el("div", "arrivals");
  if (!data?.available) {
    box.append(el("p", "empty", t("arrivals.unavailable")));
    return box;
  }
  const status = departureStatusText(data, t, locale());
  if (status.state !== "live" || Number.isFinite(data.updated)) {
    const note = el("p", "meta arrivals-status", status.text);
    note.dataset.freshness = status.state;
    box.append(note);
  }
  for (const direction of ["N", "S"]) {
    const trains = (data.arrivals[direction] || []).slice(0, ARRIVALS_SHOWN);
    const column = el("section", "arrivals-dir");
    const toward = [...new Set(trains.map((a) => a.toward))].slice(0, 2).join(" / ");
    column.append(el("h3", null, toward ? t("arrivals.toward", { place: toward }) : t(direction === "N" ? "arrivals.north" : "arrivals.south")));
    if (!trains.length) column.append(el("p", "empty", t("arrivals.none")));
    const list = el("ul");
    trains.forEach((a) => {
      const li = el("li");
      li.append(lineBadge(a.route, statuses), el("span", "arrivals-to", a.toward), el("strong", null, a.minutes === 0 ? t("arrivals.now") : t("trip.min", { min: a.minutes })));
      list.append(li);
    });
    column.append(list);
    box.append(column);
  }
  return box;
}


// ---------- route preview: the chosen option, summed up ----------

const optionFare = (option, fare) => (option.walk_only ? 0 : option.fare?.total ?? fare);

/**
 * The chosen way, at a glance: how long, when you arrive, what it costs, how far you walk, how
 * many changes, whether times are live, and any advisories. `actions` (Start, Share) go inside.
 */
export function routeSummary(option, { statuses, alerts, departures, fare, when = { mode: "now" }, actions = [] }) {
  const box = el("section", "route-summary");
  box.setAttribute("aria-label", t("preview.summary"));
  const times = tripTimes(option, departures, when);
  const head = el("div", "rs-head");
  const minutes = option.walk_only ? option.minutes
    : option.minutes + (when.mode === "now" && !isTimed(option) ? firstWait(option, departures) : 0);
  head.append(el("strong", "rs-minutes", duration(minutes)));
  (option.labels || []).filter((l) => l !== "walk").forEach((label) => head.append(el("span", `trip-tag ${label}`, t(`trip.label.${label}`))));
  const total = optionFare(option, fare);
  if (Number.isFinite(total)) head.append(el("span", "rs-fare", total === 0 ? t("fare.free") : (option.fare?.lirr_unpriced ? t("trip.plusLirr", { fare: fareText(total) }) : option.fare?.mnr_unpriced ? t("trip.plusMnr", { fare: fareText(total) }) : fareText(total))));
  box.append(head);
  box.append(el("p", "rs-times", t("preview.leaveArrive", { leave: clockText(times.leave), arrive: clockText(times.arrive) })));
  if (!option.walk_only) box.append(legChips(option, statuses));
  const facts = el("ul", "rs-facts");
  const fact = (name, text, cls = "") => { const li = el("li", cls); li.append(icon(name), el("span", null, text)); facts.append(li); };
  if (option.walk_m) fact("footprints", t("preview.walking", { distance: unitDistance(option.walk_m) }));
  if (!option.walk_only) fact("arrow-down-up", option.transfers ? tn("trip.transfers", option.transfers) : t("preview.noTransfers"));
  if (!option.walk_only) {
    const live = option.live || option.legs.some((l) => l.kind === "ride" && l.live);
    if (live || !busScheduleOutdated(option)) fact("clock", t(live ? "preview.live" : "preview.scheduled"), live ? "is-live" : "is-scheduled");
  } else if (option.estimated) fact("triangle-alert", t("walk.estimated"), "is-alert");
  box.append(facts);
  const notes = option.walk_only ? [] : advisories(optionRoutes(option), alerts);
  notes.forEach((a) => {
    const n = el("p", "rs-alert");
    const words = el("span");
    words.append(routeText(a.header));
    n.append(icon("triangle-alert"), words);
    box.append(n);
  });
  if (busScheduleOutdated(option)) {
    const n = el("p", "rs-alert planned");
    n.append(icon("clock"), el("span", null, t("bus.outdatedNote")));
    box.append(n);
  }
  if (option.planned_work?.length) {
    const n = el("p", "rs-alert planned");
    n.append(icon("calendar"), el("span", null, tn("trip.plannedWork", option.planned_work.length)));
    box.append(n);
  }
  const row = el("div", "rs-actions");
  actions.forEach((a) => a && row.append(a));
  box.append(row);
  return box;
}

/** How another option compares with the chosen one: "4 min slower · $2.90 less · 300 m less walking". */
export function tradeoffText(option, base, { fare, departures, baseDepartures, when = { mode: "now" } } = {}) {
  if (!base || option === base) return "";
  const parts = [];
  const arrive = tripTimes(option, departures, when).arrive.getTime();
  const baseArrive = tripTimes(base, baseDepartures, when).arrive.getTime();
  const min = Math.round((arrive - baseArrive) / 60000);
  if (min <= -1) parts.push(t("trade.faster", { min: -min }));
  else if (min >= 1) parts.push(t("trade.slower", { min }));
  const cost = optionFare(option, fare) - optionFare(base, fare);
  if (Number.isFinite(cost) && Math.abs(cost) >= 0.25) parts.push(t(cost < 0 ? "trade.cheaper" : "trade.pricier", { fare: fareText(Math.abs(cost)) }));
  const walk = (option.walk_m || 0) - (base.walk_m || 0);
  if (Math.abs(walk) >= 150) parts.push(t(walk < 0 ? "trade.lessWalk" : "trade.moreWalk", { distance: unitDistance(Math.abs(walk)) }));
  const changes = (option.transfers || 0) - (base.transfers || 0);
  if (!option.walk_only && !base.walk_only && changes) parts.push(tn(changes < 0 ? "trade.fewerTransfers" : "trade.moreTransfers", Math.abs(changes)));
  return parts.length ? parts.join(" · ") : t("trade.similar");
}

/** Labels for what each option is best at, among the options shown (least walking, fewest changes). */
export function bestAtLabels(options) {
  const rides = options.filter((o) => !o.walk_only);
  if (rides.length < 2) return;
  const minWalk = Math.min(...rides.map((o) => o.walk_m || 0));
  const minChanges = Math.min(...rides.map((o) => o.transfers || 0));
  const walkers = rides.filter((o) => (o.walk_m || 0) === minWalk);
  const changers = rides.filter((o) => (o.transfers || 0) === minChanges);
  const add = (o, label) => { if (!(o.labels || []).includes(label)) o.labels = [...(o.labels || []), label]; };
  // Only when it tells options apart: one clear winner that isn't already the fastest.
  if (walkers.length === 1 && Math.max(...rides.map((o) => o.walk_m || 0)) - minWalk >= 150 && !(walkers[0].labels || []).includes("fastest")) add(walkers[0], "least_walking");
  if (changers.length === 1 && !(changers[0].labels || []).includes("fastest")) add(changers[0], "fewest_transfers");
}
