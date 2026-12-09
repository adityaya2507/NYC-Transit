// "Nearby": subway entrances, cafés, food, groceries, pharmacies, parks… within a short walk
// of a point, from OpenStreetMap (see places_api.py). Picking one starts walking directions.
//   /api/nearby/?lat=&lon=&kind=   places of one kind, nearest first
//   /api/reverse/?lat=&lon=        the address at a point

import { el, icon } from "./components.js";
import { t } from "./i18n.js";
import { getJSON } from "./shell.js";
import { distanceText } from "./walk.js";
import "./i18n-nav.js";

export const NEARBY_KINDS = ["subway", "cafe", "restaurant", "grocery", "pharmacy", "park", "atm", "restroom"];
const KIND_ICONS = { subway: "train-front", cafe: "coffee", restaurant: "utensils", grocery: "shopping-basket", pharmacy: "pill", park: "trees", atm: "landmark", restroom: "info" };
const WALK_M_PER_MIN = 80;
const SHOWN = 8;

export const walkText = (place) => `${t("near.walk", { min: Math.max(1, Math.round(place.distance_m / WALK_M_PER_MIN)) })} · ${distanceText(place.distance_m)}`;
export const kindIcon = (kind) => KIND_ICONS[kind] || "map-pin";

const at = (p) => `lat=${p.lat.toFixed(5)}&lon=${p.lon.toFixed(5)}`;

/** The address at a point ({name, label, lat, lon}) or null. Never throws. */
export async function reverseGeocode(point) {
  try { return (await getJSON(`/api/reverse/?${at(point)}`, { timeout: 8000 })).place || null; } catch (_) { return null; }
}

/**
 * The nearby picker: kind chips, then a list. getCenter() resolves to {lat, lon} (or null when
 * we can't know where you are); onPick(place) is called with the chosen place.
 */
export function nearbyPicker({ getCenter, onPick, onResults }) {
  const box = el("div", "nearby");
  const chips = el("div", "nearby-chips");
  chips.setAttribute("role", "group");
  chips.setAttribute("aria-label", t("near.title"));
  const list = el("div", "nearby-list");
  list.setAttribute("aria-live", "polite");
  let kind = null;
  let seq = 0;

  NEARBY_KINDS.forEach((k) => {
    const chip = el("button", "quick-chip nearby-chip");
    chip.type = "button";
    chip.dataset.kind = k;
    chip.setAttribute("aria-pressed", "false");
    chip.append(icon(KIND_ICONS[k] || "map-pin"), el("span", null, t(`near.kind.${k}`)));
    chip.addEventListener("click", () => show(kind === k ? null : k));
    chips.append(chip);
  });

  async function show(k, center = null) {
    kind = k;
    chips.querySelectorAll(".nearby-chip").forEach((c) => c.setAttribute("aria-pressed", String(c.dataset.kind === k)));
    if (!k) { list.replaceChildren(); onResults?.([], null); return; }
    const mine = ++seq;
    list.replaceChildren(el("div", "skeleton skeleton-row"), el("div", "skeleton skeleton-row"));
    const here = center || await getCenter();
    if (mine !== seq) return;
    if (!here) { list.replaceChildren(el("p", "meta", t("near.needLocation"))); return; }
    let places;
    try {
      places = (await getJSON(`/api/nearby/?${at(here)}&kind=${k}`, { timeout: 15000 })).places || [];
    } catch (_) {
      if (mine === seq) list.replaceChildren(el("p", "meta", t("near.failed")));
      return;
    }
    if (mine !== seq) return;
    onResults?.(places.slice(0, SHOWN), k, here);
    if (!places.length) { list.replaceChildren(el("p", "meta", t("near.none"))); return; }
    const ul = el("ul", "nearby-results");
    places.slice(0, SHOWN).forEach((place) => {
      const li = el("li");
      const b = el("button", "nearby-item");
      b.type = "button";
      const words = el("span");
      words.append(el("strong", null, place.name), el("span", "meta", [place.label, walkText(place)].filter(Boolean).join(" · ")));
      // Only what OpenStreetMap lists: its own opening-hours text, never a guess or a rating.
      if (place.hours) words.append(el("span", "meta nearby-hours", t("near.hours", { hours: place.hours })));
      b.append(icon(KIND_ICONS[k] || "map-pin"), words, icon("footprints"));
      b.addEventListener("click", () => onPick({ lat: place.lat, lon: place.lon, name: place.name, label: place.label }));
      li.append(b);
      ul.append(li);
    });
    list.replaceChildren(ul, el("p", "meta nearby-source", t("near.source")));
  }

  box.append(chips, list);
  return { element: box, show };
}
