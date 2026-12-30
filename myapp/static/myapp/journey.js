// Journey mode: one trip option, followed step by step while you travel.
// It knows where you should be from the trip's times (timetable/live) and, only if you
// turn it on, from your location (kept on this device, used only while the journey is open).
// Every minute it checks the lines you still have to ride; if one gets a problem it offers
// to find another way from where you are.

import { LINE_COLORS, bullet, el, icon, routeText } from "./components.js";
import { distanceKm, severity } from "./geo.js";
import { duration, t, tn } from "./i18n.js";
import { getJSON } from "./shell.js";
import { clockText, departuresFor, exitList, isTimed, minutesUntil, rideArrivals, serviceText } from "./trip.js";
import { doorText } from "./walk.js";
import { airtrainStep, boarding, changeHow as changeHowKey, tripAhead } from "./nav-core.js";
import "./i18n-nav.js";

const STORE_KEY = "nyc-transit-journey";
const STATUS_POLL_MS = 60 * 1000;
const ARRIVALS_POLL_MS = 30 * 1000;
const TICK_MS = 15 * 1000;
const FRESH_FIX_MS = 30 * 1000; // underground there are no new fixes: an older one isn't where you are
const ARRIVED_KM = 0.06; // this close to the place you're walking to counts as there
const MAX_AGE_MS = 4 * 60 * 60 * 1000; // a stored journey older than this is forgotten

/** The journey as a list of stages, each with when it should end (epoch s, or null if unknown). */
export function stagesOf(option) {
  const stages = [];
  option.legs.forEach((leg, i) => {
    const nextRide = option.legs.slice(i + 1).find((l) => l.kind === "ride");
    // The AirTrain at JFK (airtrain.py) is a step of its own, not a street walk to the terminal.
    if (leg.how === "airtrain") stages.push({ kind: "change", leg, target: leg.to, ends: nextRide?.depart ?? null, airtrain: true });
    else if (leg.kind === "walk") stages.push({ kind: "walk", leg, target: leg.to, ends: nextRide?.depart ?? (leg.final ? option.arrive_at : null) });
    else if (leg.kind === "transfer") stages.push({ kind: "change", leg, target: leg.at, ends: nextRide?.depart ?? null });
    else {
      // Before a ride there's a wait on the platform, unless a walk or change already covers it.
      const before = stages[stages.length - 1];
      if (!before || before.kind === "ride") stages.push({ kind: "wait", leg, target: leg.from, ends: leg.depart ?? null });
      stages.push({ kind: "ride", leg, target: leg.to, ends: leg.arrive ?? null });
    }
  });
  stages.push({ kind: "arrived", leg: option.legs[option.legs.length - 1], ends: null });
  return stages;
}

/** Which stage you should be at, at `nowSeconds` (by the trip's times). */
export function stageAt(stages, nowSeconds) {
  const i = stages.findIndex((s) => s.ends === null || s.ends === undefined || s.ends > nowSeconds);
  return i === -1 ? stages.length - 1 : i;
}

/** During a ride: the next stop and how many are left, by the stop times. */
export function rideProgress(leg, nowSeconds) {
  const stops = leg.stops || [];
  const timed = stops.every((s) => Number.isFinite(s.time));
  const index = timed ? stops.findIndex((s) => s.time > nowSeconds) : 1;
  const next = index === -1 ? stops.length - 1 : Math.max(1, index);
  return { next: stops[next], left: stops.length - 1 - next + 1 };
}

/** Measured ride progress (0..100) from timed first/last stop times, or null when untimed or < 2 stops. */
export function rideProgressPercent(leg, nowSeconds) {
  const stops = Array.isArray(leg?.stops) ? leg.stops : [];
  if (stops.length < 2) return null;
  const start = stops[0]?.time;
  const end = stops[stops.length - 1]?.time;
  if (!Number.isFinite(start) || !Number.isFinite(end) || end <= start) return null;
  const pct = ((nowSeconds - start) / (end - start)) * 100;
  return Math.min(100, Math.max(0, Math.round(pct)));
}

export function saveJourney(state) {
  try { sessionStorage.setItem(STORE_KEY, JSON.stringify({ ...state, savedAt: Date.now() })); } catch (_) {}
}

export function loadJourney() {
  try {
    const state = JSON.parse(sessionStorage.getItem(STORE_KEY));
    if (!state || Date.now() - state.savedAt > MAX_AGE_MS) return null;
    if (state.option.arrive_at && state.option.arrive_at * 1000 < Date.now() - 30 * 60 * 1000) return null;
    return state;
  } catch (_) { return null; }
}

export function clearJourney() {
  try { sessionStorage.removeItem(STORE_KEY); } catch (_) {}
}

/**
 * Show the journey in `container`. Returns {stop}.
 * opts: {option, to, statuses, onEnd(), onReroute(fromPlace, avoidRoute), onStage(stage), onLocation(point)}
 */
export function runJourney(container, opts) {
  const { option } = opts;
  const stages = stagesOf(option);
  const timed = isTimed(option);
  // "I'm on the train": the rider's word beats the timetable. shift = how late (s) they
  // boarded compared with the plan, so stop-by-stop progress follows the train they're on.
  let shift = Number.isFinite(opts.shift) ? opts.shift : 0;
  let manual = Number.isInteger(opts.index);
  let index = manual ? Math.min(opts.index, stages.length - 1) : timed ? stageAt(stages, Date.now() / 1000) : 0;
  let statuses = opts.statuses || {};
  let departures = null; // minutes until trains for the next ride, as of departuresAt
  let departuresAt = 0;
  let watchId = null;
  let here = null;
  const timers = [];

  const nextRideFrom = (i) => stages.slice(i).find((s) => s.kind === "ride");

  function problem() {
    const rides = stages.slice(index).filter((s) => s.kind === "ride");
    for (const s of rides) {
      for (const route of [s.leg.route, ...(s.leg.also || [])].slice(0, 1)) {
        const status = statuses[route]?.status;
        if (severity(status) === "bad") return { route, status, stage: s };
      }
    }
    return null;
  }

  function waitFor(ride, now) {
    const due = Number.isFinite(ride.depart) && ride.depart > now;
    return boarding(ride, due ? null : departures, departuresAt, now);
  }

  /** {arrive, missed}: the planned arrival, moved by how late you're running. arrive is null when there's no saying. */
  function forecast(now) {
    const stage = stages[index];
    const ride = stage.kind === "ride" ? stage.leg : nextRideFrom(index)?.leg;
    if (!ride || !Number.isFinite(ride.arrive)) return { arrive: option.arrive_at, missed: null };
    let late = shift;
    if (stage.kind !== "ride") {
      const wait = waitFor(ride, now);
      if (wait.overdue) return { arrive: null, missed: null };
      late = wait.late;
    }
    if (!late) return { arrive: option.arrive_at, missed: null };
    return tripAhead(option.legs.slice(option.legs.indexOf(ride) + 1), ride.arrive + late, { late });
  }

  /** How to make a change: same platform, the other one, or the AirTrain. */
  function changeHow(leg, at) {
    const airtrain = airtrainStep(leg);
    if (airtrain) return t(...airtrain.how);
    return t(...changeHowKey(leg, nextRideFrom(at)?.leg.toward?.[0] || ""));
  }

  function stageTitle(stage) {
    switch (stage.kind) {
      case "walk": return t("journey.walkTo", { place: stage.target?.name || "" });
      case "change": {
        const airtrain = airtrainStep(stage.leg);
        return airtrain ? t(...airtrain.title) : t("journey.change", { place: stage.target?.name || "" });
      }
      case "wait": return t("journey.boardAt", { place: stage.leg.from?.name || "" });
      case "ride": return t("journey.getOff", { place: stage.target?.name || "" });
      default: return t("journey.arrived");
    }
  }

  function render() {
    const stage = stages[index];
    const now = Date.now() / 1000;
    const card = el("div", `journey-card ${stage.kind}`);
    const top = el("div", "journey-top");
    top.append(el("span", "meta", t("journey.step", { n: index + 1, total: stages.length })));
    const ahead = timed ? forecast(now) : null;
    if (ahead?.arrive) top.append(el("span", "journey-eta", t("journey.eta", { time: clockText(new Date(ahead.arrive * 1000)) })));
    card.append(top);
    const title = el("h3", "journey-title");
    if (stage.kind === "wait" || stage.kind === "ride") title.append(bullet(stage.leg.route), document.createTextNode(" "));
    title.append(document.createTextNode(stageTitle(stage)));
    card.append(title);

    if (stage.kind === "walk" && here && Number.isFinite(stage.target?.lat)) {
      const km = distanceKm(here, { lat: stage.target.lat, lon: stage.target.lon });
      card.append(el("p", "journey-big", km < 1 ? `${Math.round(km * 1000 / 10) * 10} m` : `${km.toFixed(1)} km`));
    }
    const ride = stage.kind === "ride" ? stage.leg : (stage.kind !== "arrived" ? nextRideFrom(index)?.leg : null);
    if (stage.kind === "ride") {
      const { next, left } = rideProgress(stage.leg, now - shift);
      if (next) card.append(el("p", "journey-big", t("journey.nextStop", { place: next.name })));
      card.append(el("p", "meta", tn("journey.stopsLeft", Math.max(1, left))));
    } else if (ride) {
      // The planned train until it's due to leave, then the next live one (or none: it has probably gone).
      const wait = waitFor(ride, now);
      const minutes = wait.at === null ? null : minutesUntil(wait.at);
      if (wait.overdue) card.append(el("p", "nav-warn", t("alert.maybeMissed", { line: ride.route })));
      if (minutes !== null) {
        const line = el("p", `journey-big ${ride.live ? "live" : ""}`);
        line.append(icon("clock"), document.createTextNode(` ${minutes === 0 ? t("journey.trainNow") : t("journey.trainIn", { min: minutes })}`));
        card.append(line);
      }
      card.append(el("p", "meta", `${t("trip.toward", { place: ride.toward.join(" / ") })}`));
      // Express or local (CL-40): which of the trains on this platform to take, before boarding.
      const service = stage.kind === "wait" ? serviceText(ride) : "";
      if (service) card.append(el("p", `trip-how trip-service ${ride.service.type}`, service));
      if (stage.kind === "walk" && timed && Number.isFinite(option.leave_at) && option.leave_at > now) {
        card.append(el("p", "meta", t("journey.leaveIn", { min: minutesUntil(option.leave_at) })));
      }
    } else if (stage.kind === "arrived" && option.exits?.length) {
      card.append(el("p", "meta", t("exit.title", { place: stage.leg.to?.name || "", n: option.exits.length })));
    }
    if (ahead?.missed) {
      const { route, from, depart } = ahead.missed;
      card.append(el("p", "nav-warn", t("alert.connectionRisk", { line: route, place: from?.name || "", time: clockText(new Date(depart * 1000)) })));
    }
    if (stage.kind === "walk" && (stage.leg.entrance || stage.leg.exit)) {
      card.append(el("p", "meta", stage.leg.exit ? doorText(stage.leg.exit, false) : doorText(stage.leg.entrance, true)));
    }
    if (stages[index + 1]?.kind === "ride") card.append(boardBox(stages[index + 1]));
    if (stage.kind === "change") card.append(el("p", "meta", changeHow(stage.leg, index)));

    const trouble = problem();
    const parts = [card];
    if (trouble) {
      const banner = el("div", "journey-alert");
      const text = el("p");
      text.append(icon("triangle-alert"), document.createTextNode(` ${t("journey.disrupted", { line: trouble.route, status: trouble.status })}`));
      const button = el("button", "btn primary small", t("journey.reroute"));
      button.type = "button";
      button.addEventListener("click", () => opts.onReroute(rerouteFrom(), trouble.route));
      banner.append(text, button);
      parts.push(banner);
    }

    const nav = el("div", "journey-nav");
    const prev = el("button", "btn small", t("journey.prev"));
    prev.type = "button";
    prev.disabled = index === 0;
    prev.addEventListener("click", () => { manual = true; go(index - 1); });
    const next = el("button", "btn small primary", t("journey.next"));
    next.type = "button";
    next.disabled = index === stages.length - 1;
    next.addEventListener("click", () => { manual = true; go(index + 1); });
    nav.append(prev, next);
    parts.push(nav);

    parts.push(timeline(now));

    const location = el("div", "journey-location");
    const toggle = el("button", "btn small", watchId === null ? t("journey.useLocation") : t("journey.locationOn"));
    toggle.type = "button";
    toggle.setAttribute("aria-pressed", String(watchId !== null));
    toggle.prepend(icon("navigation"));
    toggle.addEventListener("click", () => (watchId === null ? follow() : unfollow()));
    location.append(toggle, el("p", "meta", t("journey.locationHelp")));
    parts.push(location);

    const end = el("button", "btn", t("journey.end"));
    end.type = "button";
    end.addEventListener("click", () => { stop(); opts.onEnd(); });
    parts.push(end);
    container.replaceChildren(...parts);
  }

  /** Before a ride: "I'm on the train" jumps to the ride; "Missed it?" plans again from here. */
  function boardBox(rideStage) {
    const box = el("div", "journey-board");
    const on = el("button", "btn primary small", t("journey.onTrain"));
    on.type = "button";
    on.prepend(icon("train-front"));
    on.addEventListener("click", () => {
      const now = Date.now() / 1000;
      shift = Number.isFinite(rideStage.leg.depart) ? Math.max(0, now - rideStage.leg.depart) : 0;
      manual = true;
      go(index + 1);
      opts.onBoarded?.(rideStage.leg);
    });
    box.append(on, el("p", "meta", t("journey.onTrainHint")));
    if (index > 0 || stages[index].kind !== "walk") {
      const missed = el("button", "text-btn", t("journey.missed"));
      missed.type = "button";
      missed.addEventListener("click", () => opts.onReroute(rerouteFrom(), null));
      box.append(missed);
    }
    return box;
  }

  /** The whole trip as a timeline: what to do at each step, when, and whether that time is live. */
  function timeline(now) {
    const list = el("ol", "journey-steps timeline");
    stages.forEach((s, i) => {
      const li = el("li", `tl-${s.kind} ${i < index ? "done" : i === index ? "current" : ""}`.trim());
      const route = s.kind === "wait" || s.kind === "ride" ? s.leg.route : null;
      if (route) li.style.setProperty("--line", LINE_COLORS[route] || "var(--muted)");
      const button = el("button", "tl-head");
      button.type = "button";
      if (i === index) button.setAttribute("aria-current", "step");
      const title = el("span", "tl-title");
      if (route) title.append(bullet(route, "small"), document.createTextNode(" "));
      title.append(document.createTextNode(stageTitle(s)));
      button.append(title);
      if (Number.isFinite(s.ends) && s.kind !== "arrived") {
        const when = el("span", `tl-time ${s.leg?.live ? "live" : ""}`.trim(), clockText(new Date(s.ends * 1000)));
        button.append(when);
      }
      button.addEventListener("click", () => { manual = true; go(i); });
      li.append(button);
      const detail = el("div", "tl-detail");
      if (s.kind === "walk") {
        if (Number.isFinite(s.leg.minutes)) detail.append(el("p", "meta", t("journey.walkMin", { min: Math.max(1, Math.round(s.leg.minutes)) })));
        if (i === 0 && timed && option.leave_at > now) detail.append(el("p", "meta", t("journey.leaveBy", { time: clockText(new Date(option.leave_at * 1000)) })));
      } else if (s.kind === "wait") {
        detail.append(el("p", "meta", t("trip.toward", { place: (s.leg.toward || []).join(" / ") })));
        if (Number.isFinite(s.leg.depart)) {
          const tag = el("p", `tl-source ${s.leg.live ? "live" : "scheduled"}`, t(s.leg.live ? "trip.liveTrain" : "trip.scheduledTrain", { time: clockText(new Date(s.leg.depart * 1000)) }));
          detail.append(tag);
        }
      } else if (s.kind === "ride") {
        const stops = s.leg.stops || [];
        const ahead = stops.slice(1).filter((stop) => !Number.isFinite(stop.time) || stop.time > now - 30);
        detail.append(el("p", "meta", `${tn("journey.stopsLeft", Math.max(1, i < index ? 0 : ahead.length || stops.length - 1))} · ${duration(Math.max(1, s.leg.minutes || 0))}`));
        if (stops.length > 2) {
          const more = el("details", "tl-stops");
          more.append(el("summary", null, t("journey.showStops", { n: stops.length - 1 })));
          const ol = el("ol");
          stops.slice(1).forEach((stop) => {
            const item = el("li", Number.isFinite(stop.time) && stop.time <= now ? "passed" : "");
            item.append(el("span", null, stop.name));
            if (Number.isFinite(stop.time)) item.append(el("span", "meta", clockText(new Date(stop.time * 1000))));
            ol.append(item);
          });
          more.append(ol);
          detail.append(more);
        }
      } else if (s.kind === "change") {
        detail.append(el("p", "meta", changeHow(s.leg, i)));
      } else if (s.kind === "arrived") {
        if (timed) detail.append(el("p", "meta", t("journey.eta", { time: clockText(new Date(option.arrive_at * 1000)) })));
        if (option.exits?.length) detail.append(exitList(option.exits, s.leg.to?.name || s.leg.from?.name || "", false));
      }
      if (detail.childNodes.length) li.append(detail);
      list.append(li);
    });
    const legend = el("p", "tl-legend meta");
    legend.append(el("span", "tl-source live", t("journey.liveTag")), el("span", "tl-source scheduled", t("journey.scheduledTag")));
    const box = el("section", "journey-timeline");
    box.setAttribute("aria-label", t("journey.timeline"));
    box.append(el("h4", "sub-title", t("journey.timeline")), list, legend);
    return box;
  }

  /** Where to plan from if the rest of the trip has to change: the next station you'll be at. */
  function rerouteFrom() {
    const stage = stages[index];
    if (here && Date.now() - here.at < FRESH_FIX_MS) return { lat: here.lat, lon: here.lon, name: t("trip.myLocation"), here: true };
    if (stage.kind === "ride") {
      const { next } = rideProgress(stage.leg, Date.now() / 1000 - shift);
      if (next) return { id: next.id, name: next.name };
    }
    const target = stage.target?.id ? stage.target : nextRideFrom(index)?.leg.from;
    return target ? { id: target.id, name: target.name } : null;
  }

  function go(i) {
    index = Math.max(0, Math.min(stages.length - 1, i));
    saveJourney({ option, to: opts.to, from: opts.from, index, manual, shift });
    departures = null;
    loadDepartures();
    opts.onStage?.(stages[index]);
    render();
  }

  async function loadDepartures() {
    const ride = stages[index].kind === "ride" ? null : nextRideFrom(index)?.leg;
    if (!ride) return;
    try {
      departures = departuresFor(ride, await rideArrivals(ride));
      departuresAt = Date.now() / 1000;
      render();
    } catch (_) { /* no live data */ }
  }

  async function loadStatuses() {
    try {
      statuses = (await getJSON("/api/status/")).routes || statuses;
      render();
    } catch (_) {}
  }

  function tick() {
    if (timed && !manual) {
      const auto = stageAt(stages, Date.now() / 1000);
      if (auto > index) { go(auto); return; }
    }
    render();
  }

  function follow() {
    if (!("geolocation" in navigator)) return;
    watchId = navigator.geolocation.watchPosition((pos) => {
      here = { lat: pos.coords.latitude, lon: pos.coords.longitude, at: Date.now() };
      opts.onLocation?.(here);
      const stage = stages[index];
      if (stage.kind === "walk" && Number.isFinite(stage.target?.lat) && distanceKm(here, { lat: stage.target.lat, lon: stage.target.lon }) < ARRIVED_KM) go(index + 1);
      else render();
    }, () => { unfollow(); }, { enableHighAccuracy: true, maximumAge: 15000, timeout: 20000 });
    render();
  }

  function unfollow() {
    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
    watchId = null;
    here = null;
    opts.onLocation?.(null);
    render();
  }

  function stop() {
    timers.forEach(clearInterval);
    if (watchId !== null) navigator.geolocation.clearWatch(watchId);
    watchId = null;
    clearJourney();
  }

  timers.push(setInterval(tick, TICK_MS), setInterval(loadStatuses, STATUS_POLL_MS), setInterval(loadDepartures, ARRIVALS_POLL_MS));
  saveJourney({ option, to: opts.to, from: opts.from, index });
  loadDepartures();
  opts.onStage?.(stages[index]);
  render();
  return { stop, stage: () => stages[index] };
}

export const journeyAlertText = (alert) => routeText(alert.header);
