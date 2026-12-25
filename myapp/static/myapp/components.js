// Small DOM components shared across the existing vanilla JavaScript frontend.
import { t, tStatus } from "./i18n.js";
import { severity } from "./geo.js";

export function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}
// Official MTA line colors.
export const LINE_COLORS = {
  1: "#EE352E", 2: "#EE352E", 3: "#EE352E",
  4: "#00933C", 5: "#00933C", 6: "#00933C",
  7: "#B933AD",
  A: "#0039A6", C: "#0039A6", E: "#0039A6",
  B: "#FF6319", D: "#FF6319", F: "#FF6319", M: "#FF6319",
  G: "#6CBE45",
  J: "#996633", Z: "#996633",
  L: "#A7A9AC",
  N: "#FCCC0A", Q: "#FCCC0A", R: "#FCCC0A", W: "#FCCC0A",
  GS: "#808183", FS: "#808183", H: "#808183",
  SI: "#0039A6",
};
// Long Island Rail Road branches: [name, official color, short label for the bullet].
export const LIRR_LINES = {
  "LIRR-1": ["Babylon Branch", "#00985F", "BAB"],
  "LIRR-2": ["Hempstead Branch", "#CE8E00", "HEM"],
  "LIRR-3": ["Oyster Bay Branch", "#00AF3F", "OB"],
  "LIRR-4": ["Ronkonkoma Branch", "#A626AA", "RON"],
  "LIRR-5": ["Montauk Branch", "#00B2A9", "MTK"],
  "LIRR-6": ["Long Beach Branch", "#FF6319", "LB"],
  "LIRR-7": ["Far Rockaway Branch", "#6E3219", "FR"],
  "LIRR-8": ["West Hempstead Branch", "#00A1DE", "WH"],
  "LIRR-9": ["Port Washington Branch", "#C60C30", "PW"],
  "LIRR-10": ["Port Jefferson Branch", "#006EC7", "PJ"],
  "LIRR-12": ["City Terminal Zone", "#4D5357", "CTZ"],
};
export const isLirr = (route) => Object.hasOwn(LIRR_LINES, route);
// Metro-North lines (ids from the MTA's Metro-North GTFS): [name, official color from its routes.txt, bullet label].
export const MNR_LINES = {
  "MNR-1": ["Hudson Line", "#009B3A", "HUD"],
  "MNR-2": ["Harlem Line", "#0039A6", "HAR"],
  "MNR-3": ["New Haven Line", "#EE0034", "NH"],
  "MNR-4": ["New Canaan Branch", "#EE0034", "NC"],
  "MNR-5": ["Danbury Branch", "#EE0034", "DAN"],
  "MNR-6": ["Waterbury Branch", "#EE0034", "WAT"],
};
export const isMnr = (route) => Object.hasOwn(MNR_LINES, route);
// NYC Ferry routes (ids and colours from NYC Ferry's GTFS): [name, colour, bullet label].
export const NYCF_LINES = {
  "NYCF-AS": ["Astoria", "#FF6B00", "AST"],
  "NYCF-ER": ["East River", "#00839C", "ER"],
  "NYCF-RS": ["Rockaway-Soundview", "#4E008E", "RS"],
  "NYCF-SB": ["South Brooklyn", "#FFD100", "SB"],
  "NYCF-SG": ["St. George", "#D0006F", "SG"],
};
export const isNycFerry = (route) => String(route || "").startsWith("NYCF-");
/** A railroad line (LIRR or Metro-North): its own ticket. */
export const isRail = (route) => isLirr(route) || isMnr(route);
/** The map's "show" switch for a railroad station kind ("lirr" or "mnr"); null for anything else. */
export const RAIL_SWITCHES = { lirr: "show-lirr", mnr: "show-mnr" };
export const railSwitchFor = (kind) => RAIL_SWITCHES[kind] || null;
/**
 * Should the map leave this railroad line out altogether (not even drawn faded)?
 * Yes when its railroad's switch is off, unless the line is focused or a trip is on show.
 * state: { showLirr, showMnr, focusLine, inTrip }. Subway lines are never hidden here.
 */
export function railLineHidden(route, { showLirr = false, showMnr = false, focusLine = null, inTrip = false } = {}) {
  if (!isRail(route) || focusLine === route || inTrip) return false;
  return isMnr(route) ? !showMnr : !showLirr;
}
/** MTA bus routes: B63, Bx12, M15-SBS, Q43, S79-SBS, QM68... (subway lines never mix letters and digits like this). */
export const isBus = (route) => /^(B|Bx|BX|M|Q|S|X|BM|BxM|QM|SIM)\d/.test(String(route || ""));
export const BUS_COLOR = "#0B7A75"; // one colour for local buses, unlike any subway line (and never red)
for (const [route, [, color]] of Object.entries({ ...LIRR_LINES, ...MNR_LINES, ...NYCF_LINES })) LINE_COLORS[route] = color;
export const DARK_TEXT_LINES = ["N", "Q", "R", "W", "LIRR-1", "LIRR-2", "LIRR-3", "LIRR-5", "LIRR-6", "LIRR-8", "NYCF-SB"]; // light bullets need black letters
export const DISPLAY_NAMES = { GS: "S", FS: "S", H: "S", SI: "SIR" }; // the feed's ids vs what riders call them
export const LINE_NAMES = { GS: "42 St Shuttle", FS: "Franklin Av Shuttle", H: "Rockaway Park Shuttle", SI: "Staten Island Railway" };


export const shortName = (route) => (isLirr(route) ? LIRR_LINES[route][2] : isMnr(route) ? MNR_LINES[route][2]
  : isNycFerry(route) ? (NYCF_LINES[route]?.[2] || route.slice(5)) : DISPLAY_NAMES[route] || route);
export const longName = (route) =>
  isLirr(route) ? `LIRR ${LIRR_LINES[route][0]}`
  : isMnr(route) ? `Metro-North ${MNR_LINES[route][0]}`
  : isNycFerry(route) ? `NYC Ferry ${NYCF_LINES[route]?.[0] || route.slice(5)}`
  : route === "6X" || route === "7X" ? t("line.express", { route: route[0] })
  : Object.hasOwn(LINE_NAMES, route) ? t(`line.${route}`) : t("line.name", { route });
// Our own icons (brand/icons/), drawn in the same 24px, 2px-stroke style as the Lucide set.
export const BRAND_ICONS = new Set(["college", "activity", "arrow-right", "board", "briefcase", "chart", "chevron-down", "cloud-off", "compass",
  "elevator", "eye", "history", "house", "hub", "moon", "settings-2", "signal", "sparkle", "sun", "user-round"]);
export const iconUrl = (name) => new URL(`./${BRAND_ICONS.has(name) ? "brand/icons" : "vendor/lucide"}/${name}.svg`, import.meta.url).href;
export function icon(name) {
  const node = el("span", `icon icon-${name}`);
  node.setAttribute("aria-hidden", "true");
  node.style.setProperty("--icon", `url("${iconUrl(name)}")`);
  return node;
}
export function bullet(route, size = "") {
  const express = route === "6X" || route === "7X";
  const base = express ? route[0] : route;
  const node = el("span", `bullet ${size}${express ? " express" : ""}`.trim());
  node.style.setProperty("--line", LINE_COLORS[base] || "#808183");
  if (DARK_TEXT_LINES.includes(base)) node.classList.add("dark-text");
  if (shortName(base).length > 1) node.classList.add("wide");
  if (isRail(base)) node.classList.add("lirr"); // railroad bullets share the rounded-square shape
  if (isNycFerry(base)) node.classList.add("ferry", "wide");
  if (isBus(base)) { node.classList.add("bus"); node.style.setProperty("--line", /SBS$/.test(base) ? "#00A1DE" : BUS_COLOR); }
  if (base === "SIF") { // Staten Island Ferry
    node.classList.add("ferry", "wide");
    node.style.setProperty("--line", "#f47b20");
    node.append(el("span", "bullet-label", t("ferry.short")));
    node.setAttribute("role", "img");
    node.setAttribute("aria-label", t("ferry.name"));
    return node;
  }
  node.append(el("span", "bullet-label", shortName(base)));
  node.setAttribute("role", "img");
  node.setAttribute("aria-label", express ? t("line.express", { route: base }) : longName(route));
  return node;
}
export function routeText(text) {
  const fragment = document.createDocumentFragment();
  for (const part of String(text).split(/(\[[^\]\r\n]+\])/g)) {
    const token = part.slice(1, -1).trim();
    const route = token.toUpperCase();
    const symbol = new Map([["shuttle bus icon", ["bus", t("symbol.shuttleBus")]], ["accessibility icon", ["accessibility", t("access.title")]]]).get(token.toLowerCase().replace(/\s+/g, " "));
    if (part.startsWith("[") && symbol) {
      const label = el("span", "inline-symbol");
      label.append(icon(symbol[0]), document.createTextNode(symbol[1]));
      fragment.append(label);
    } else if (part.startsWith("[") && (Object.hasOwn(LINE_COLORS, route) || ["6X", "7X", "S", "SIR"].includes(route))) {
      fragment.append(bullet(route === "S" ? "GS" : route === "SIR" ? "SI" : route, "text-bullet"));
    } else fragment.append(document.createTextNode(part));
  }
  return fragment;
}
export function accessibilityText(status) {
  const keys = {
    "ADA accessible": "access.full",
    "Partially ADA accessible": "access.partial",
    "Not ADA accessible": "access.no",
  };
  return t(Object.hasOwn(keys, status) ? keys[status] : "access.unknown");
}
export function saveControl({saved, pending, label, key, onClick}) {
  const button = el("button", `save${saved ? " on" : ""}`);
  button.type = "button"; button.dataset.key = key;
  button.disabled = pending;
  button.setAttribute("aria-pressed", String(saved));
  button.setAttribute("aria-busy", String(pending));
  button.append(icon("star"), document.createTextNode(t(saved ? `saved.${label}` : `save.${label}`)));
  button.addEventListener("click", onClick);
  return button;
}
export const expansion = new Map();
export function alertPreview(title, alerts, key, renderItem, empty) {
  const section = el("section", "alert-preview");
  section.append(el("h3", null, `${title} (${alerts.length})`));
  const list = el("div", "alert-items");
  list.id = `alerts-${key.replace(/[^a-zA-Z0-9-]/g, "-")}`;
  const expanded = expansion.get(key) || false;
  list.append(...(alerts.length ? alerts.slice(0, expanded ? alerts.length : 2).map(renderItem) : [el("p", "empty", empty)]));
  section.append(list);
  if (alerts.length > 2) {
    const button = el("button", "text-btn disclosure");
    button.type = "button"; button.dataset.key = `expand-${key}`;
    button.setAttribute("aria-controls", list.id);
    const update = () => {
      const open = expansion.get(key) || false;
      button.setAttribute("aria-expanded", String(open));
      button.replaceChildren(icon(open ? "minus" : "plus"), document.createTextNode(open ? t("seeLess") : t("seeMore", { n: alerts.length - 2 })));
      list.replaceChildren(...alerts.slice(0, open ? alerts.length : 2).map(renderItem));
    };
    button.addEventListener("click", () => { expansion.set(key, !expansion.get(key)); update(); });
    update(); section.append(button);
  }
  return section;
}
export function equipmentReport(o, when) {
  const item = el("article", `outage${o.accessible_route ? " accessible" : ""}`);
  const heading = el("h4");
  const type = ["Elevator", "Escalator"].includes(o.type) ? t(`equip.${o.type}`) : o.type;
  heading.append(icon(o.type === "Elevator" ? "arrow-up-down" : "move-up-right"), document.createTextNode(`${type}${o.equipment ? ` · ${o.equipment}` : ""}`));
  item.append(heading, el("p", null, o.station));
  if (o.serving) item.append(el("p", null, t("equip.location", { text: o.serving })));
  if (o.reason) item.append(el("p", null, t("equip.reason", { text: o.reason })));
  const notes = [];
  if (o.accessible_route) notes.push(t("equip.stepFree"));
  if (o.since) notes.push(t(o.upcoming ? "equip.scheduledStart" : "equip.outSince", { when: when(o.since) }));
  notes.push(o.back ? t(new Date(o.back) < new Date() ? "equip.wasDue" : "equip.estimatedReturn", { when: when(o.back) }) : t("equip.returnUnknown"));
  // Spanish times end in "p.m.", so joining with ". " could leave "p.m.."
  item.append(el("p", "meta", notes.join(". ").replace(/\.\.(?=\s|$)/g, ".")));
  return item;
}

// "Planned - Part Suspended" -> "Planned work", "Good Service" -> "Good service", "Delays" -> "Delays"
export function statusWord(status = "Good Service") {
  if (severity(status) === "planned") return tStatus("Planned work");
  return tStatus(status.charAt(0) + status.slice(1).toLowerCase());
}
// Lines in the order riders know them (and the MTA's boards use).
export const LINE_ORDER = ["1", "2", "3", "4", "5", "6", "7", "A", "C", "E", "B", "D", "F", "M", "G", "J", "Z", "L", "N", "Q", "R", "W", "GS", "FS", "H", "SI"];
