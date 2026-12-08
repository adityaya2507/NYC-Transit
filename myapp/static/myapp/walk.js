// Walking directions for the first and last walks of a trip (door to station, station to door).
//   /api/walk/?from=lat,lon&to=lat,lon   route + turn-by-turn steps (see walking.py)
// The router is a free public OpenStreetMap service; when it can't answer, the server sends a
// labelled straight-line estimate with no steps, and we say so rather than drawing a fake route.

import { el, icon } from "./components.js";
import { duration, locale, t } from "./i18n.js";
import { getJSON } from "./shell.js";
import "./i18n-nav.js";

const FT_PER_M = 3.28084;
const M_PER_MI = 1609.344;
const FEET_UNTIL_M = 0.1 * M_PER_MI; // under a tenth of a mile, say feet
const FEET_ROUND = 50;
const WALK_TIMEOUT_MS = 9000;
const MAP_POINT_URL = "https://www.google.com/maps/search/?api=1&query=";
const KIND_ICONS = { elevator: "accessibility", ramp: "accessibility", escalator: "move-up-right" };

const answers = new Map(); // "lat,lon>lat,lon" -> Promise<walk>

const pointText = (p) => `${Number(p.lat).toFixed(5)},${Number(p.lon).toFixed(5)}`;

/** The two ends of a walk leg: from the door (or station exit) to the station entrance (or door). */
export function walkEnds(leg) {
  if (!Number.isFinite(leg?.from?.lat) || !Number.isFinite(leg?.to?.lat)) return null;
  const from = leg.exit && Number.isFinite(leg.exit.lat) ? leg.exit : leg.from;
  const to = leg.entrance && Number.isFinite(leg.entrance.lat) ? leg.entrance : leg.to;
  return { from, to };
}

/** Street walks only: to or from an address/place, not changes inside or between stations. */
export const isStreetWalk = (leg) => leg?.kind === "walk" && !leg.transfer && !!walkEnds(leg) && (!leg.from.id || !leg.to.id);

/** The walk between two points; cached for the page's life (and by the server/browser for a day). */
export function fetchWalk(from, to) {
  const key = `${pointText(from)}>${pointText(to)}`;
  if (!answers.has(key)) {
    const request = getJSON(`/api/walk/?from=${pointText(from)}&to=${pointText(to)}`, { timeout: WALK_TIMEOUT_MS });
    request.catch(() => answers.delete(key)); // try again next time
    answers.set(key, request);
  }
  return answers.get(key);
}

export const walkForLeg = (leg) => {
  const ends = walkEnds(leg);
  return ends ? fetchWalk(ends.from, ends.to) : Promise.reject(new Error("no ends"));
};

export function distanceText(metres) {
  if (metres < FEET_UNTIL_M) return t("walk.ft", { n: Math.max(FEET_ROUND, Math.round((metres * FT_PER_M) / FEET_ROUND) * FEET_ROUND) });
  return t("walk.mi", { n: (metres / M_PER_MI).toFixed(1) });
}

const MODIFIER_KEYS = {
  left: "left", right: "right", "slight left": "slightLeft", "slight right": "slightRight",
  "sharp left": "sharpLeft", "sharp right": "sharpRight", uturn: "uturn", straight: "straight",
};

/** One turn-by-turn step as words: "Turn left onto West 45th Street". */
export function stepText(step, place = "") {
  const road = (step.name || "").trim();
  const named = (key) => (road ? t(`walk.${key}`, { road }) : t(`walk.${key}NoName`));
  switch (step.type) {
    case "depart": return road ? t("walk.depart", { road }) : t("walk.departNoName");
    case "arrive": return place ? t("walk.arriveAt", { place }) : t("walk.arrive");
    case "head": return t("walk.head", { dir: t(`walk.dir.${step.compass || "N"}`) });
    case "roundabout": case "rotary": case "exit roundabout": case "exit rotary": return named("roundabout");
    default: return named(MODIFIER_KEYS[step.modifier] || "straight");
  }
}

/** "Enter at the NW corner of 6th Ave & 50th St · elevator" */
export function doorText(door, entering = true) {
  if (!door) return "";
  const where = door.streets ? t("exit.corner", { corner: door.corner, streets: door.streets }) : t("exit.side", { corner: door.corner });
  return t(entering ? "walk.enterAt" : "walk.exitAt", { place: where });
}

function doorLine(door, entering) {
  const line = el("a", "walk-door");
  line.href = `${MAP_POINT_URL}${door.lat},${door.lon}`;
  line.target = "_blank";
  line.rel = "noopener";
  line.append(icon(KIND_ICONS[door.kind] || (entering ? "log-in" : "log-out")));
  const text = el("span");
  text.append(el("strong", null, doorText(door, entering)));
  if (door.kind) text.append(el("span", "meta", t(`exit.kind.${door.kind}`)));
  line.append(text);
  return line;
}

/**
 * The street part of a walk leg: which entrance/exit, then (once loaded) distance, a
 * collapsible turn-by-turn list and the map credit. onRoute(walk) lets the map draw the line.
 */
export function walkDetails(leg, { onRoute } = {}) {
  const box = el("div", "walk-details");
  if (leg.exit) box.append(doorLine(leg.exit, false));
  if (leg.entrance) box.append(doorLine(leg.entrance, true));
  if (!walkEnds(leg)) return box;
  const status = el("p", "meta walk-status", t("walk.loading"));
  status.setAttribute("aria-live", "polite");
  box.append(status);
  walkForLeg(leg).then((walk) => {
    status.textContent = t("walk.summary", { min: Math.max(1, Math.round(walk.duration_s / 60)), dist: distanceText(walk.distance_m) });
    if (walk.estimated) {
      box.append(el("p", "meta walk-estimated", t("walk.estimated")));
      return;
    }
    if (walk.steps?.length) {
      const steps = el("details", "walk-steps");
      const summary = el("summary");
      summary.append(icon("footprints"), document.createTextNode(t("walk.steps")));
      const list = el("ol", "walk-step-list");
      const place = leg.to?.name || "";
      for (const step of walk.steps) {
        const item = el("li");
        item.append(el("span", null, stepText(step, place)));
        if (step.distance_m >= 1 && step.type !== "arrive") item.append(el("span", "meta", distanceText(step.distance_m)));
        list.append(item);
      }
      steps.append(summary, list);
      box.append(steps);
    }
    const credit = el("p", "meta walk-credit");
    credit.append(document.createTextNode(`${walk.attribution || "© OpenStreetMap contributors"} · `));
    const fix = el("a", null, t("walk.fix"));
    fix.href = walk.fix_the_map || "https://www.openstreetmap.org/fixthemap";
    fix.target = "_blank";
    fix.rel = "noopener";
    credit.append(fix);
    box.append(credit);
    onRoute?.(walk);
  }).catch(() => { status.textContent = t("walk.failed"); });
  return box;
}

// ---------- walking-only trips ----------

const clock = (date) => date.toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });
const plainPoint = (p) => ({ id: null, name: p.name || "", lat: p.lat, lon: p.lon });

/** A trip option that is just a walk, in the same shape the planner's options have. */
export function walkOption(from, to, walk) {
  const minutes = Math.max(1, Math.round(walk.duration_s / 60));
  const now = Date.now() / 1000;
  return {
    walk_only: true, minutes, labels: ["walk"], transfers: 0, stops: 0, walk_m: Math.round(walk.distance_m),
    leave_at: now, arrive_at: now + walk.duration_s, estimated: !!walk.estimated,
    legs: [{ kind: "walk", from: plainPoint(from), to: plainPoint(to), minutes, final: true }],
  };
}

/** The card for a walking-only option: time, distance, arrival; "Walking is faster" when it is. */
export function walkCard(option, { faster = false, onOpen } = {}) {
  const card = el("button", `trip-option walk-option${faster ? " best" : ""}`);
  card.type = "button";
  const top = el("div", "trip-option-top");
  top.append(el("strong", "trip-minutes", duration(option.minutes)));
  const tags = el("span", "trip-tags");
  if (faster) tags.append(el("span", "trip-tag fastest", t("walk.faster")));
  top.append(tags);
  const what = el("p", "walk-option-what");
  what.append(icon("footprints"), el("span", null, t("walk.only")));
  card.append(top, what, el("p", "meta", t("walk.onlyFacts", {
    dist: distanceText(option.walk_m), time: clock(new Date(option.arrive_at * 1000)),
  })));
  if (option.estimated) card.append(el("p", "meta walk-estimated", t("walk.estimated")));
  card.addEventListener("click", () => onOpen?.());
  return card;
}

/** When you'd get there on a planner option, in epoch seconds (live wait included when known). */
export function arrivalOf(option, waitMinutes = 0) {
  if (Number.isFinite(option.arrive_at)) return option.arrive_at;
  return Date.now() / 1000 + (option.minutes + waitMinutes) * 60;
}
