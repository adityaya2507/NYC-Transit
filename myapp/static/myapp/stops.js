// Stops page: pick a train, see every stop it makes (north/far end first), its
// branches, and the lines you can change to at each stop.
//   /api/line/<route>/  the stops (transit.py)
//   /api/status/        how the subway lines are running

import { LINE_COLORS, LINE_ORDER, LIRR_LINES, bullet, el, icon, isLirr, longName, statusWord } from "./components.js";
import { severity } from "./geo.js";
import { t } from "./i18n.js";
import { getJSON, initShell, markReady } from "./shell.js";

const LIRR_ORDER = Object.keys(LIRR_LINES);
const $ = (id) => document.getElementById(id);
const cache = new Map();
let statuses = {};
let current = null;

function fillPicker() {
  const select = $("stops-line");
  const choose = el("option", null, t("stops.choose"));
  choose.value = "";
  const group = (label, routes) => {
    const node = el("optgroup");
    node.label = label;
    node.append(...routes.map((route) => {
      const option = el("option", null, longName(route));
      option.value = route;
      return option;
    }));
    return node;
  };
  select.replaceChildren(choose, group(t("lirr.subwayGroup"), LINE_ORDER), group("LIRR", LIRR_ORDER));
  select.value = current || "";
  $("stops-chips").replaceChildren(...[...LINE_ORDER, ...LIRR_ORDER].map((route) => {
    const chip = el("button", "line-chip");
    chip.type = "button";
    chip.setAttribute("aria-pressed", String(route === current));
    chip.setAttribute("aria-label", longName(route));
    chip.title = longName(route);
    chip.append(bullet(route));
    chip.addEventListener("click", () => choose_(route));
    return chip;
  }));
}

function stopRow(route, stop) {
  const li = el("li");
  const link = el("a", "line-stop");
  link.href = isLirr(route) || stop.id.startsWith("L") ? `/map/?station=${encodeURIComponent(stop.id)}` : `/station/${encodeURIComponent(stop.id)}/`;
  link.append(el("span", "line-stop-name", stop.name));
  const others = el("span", "station-lines");
  stop.lines.filter((r) => r !== route).forEach((r) => others.append(bullet(r, "small")));
  link.append(others);
  li.append(link);
  return li;
}

function stopList(route, stops) {
  const ol = el("ol", "line-stop-list big");
  ol.style.setProperty("--line", LINE_COLORS[route] || "#808183");
  [...stops].reverse().forEach((stop) => ol.append(stopRow(route, stop)));
  return ol;
}

function render() {
  const box = $("stops-result");
  if (!current) { box.hidden = true; return; }
  box.hidden = false;
  const data = cache.get(current);
  if (!data) { box.replaceChildren(el("p", "meta", t("map.loading"))); return; }
  if (data.error) { box.replaceChildren(el("p", "empty", t("line.stopsFailed"))); return; }
  const head = el("div", "stops-head");
  head.append(bullet(current, "big"));
  const titles = el("div");
  titles.append(el("h2", null, longName(current)));
  const count = data.stops.length + data.branches.reduce((n, b) => n + b.stops.length, 0);
  const facts = [t("line.allStops", { n: count }), t("line.between", { a: data.south, b: data.north })];
  titles.append(el("p", "meta", facts.join(" · ")));
  if (!isLirr(current)) {
    const status = statuses[current]?.status;
    titles.append(el("p", `details-status ${severity(status)}`, statusWord(status)));
  }
  head.append(titles);
  const actions = el("div", "detail-actions");
  const onMap = el("a", "btn");
  onMap.href = `/map/?line=${encodeURIComponent(current)}`;
  onMap.append(icon("map"), document.createTextNode(t("details.onMap")));
  actions.append(onMap);
  const parts = [head, actions, stopList(current, data.stops)];
  data.branches.forEach((b) => parts.push(el("h3", "branch-title", t("line.branch", { place: b.toward })), stopList(current, b.stops)));
  box.replaceChildren(...parts);
}

async function choose_(route) {
  current = route || null;
  const url = new URL(window.location.href);
  if (current) url.searchParams.set("line", current); else url.searchParams.delete("line");
  window.history.replaceState(null, "", url);
  fillPicker();
  render();
  if (current && !cache.has(current)) {
    const wanted = current;
    try { cache.set(wanted, await getJSON(`/api/line/${encodeURIComponent(wanted)}/`)); } catch (_) { cache.set(wanted, { error: true }); }
    if (current === wanted) render();
  }
}

$("stops-line").addEventListener("change", (event) => choose_(event.target.value));
initShell({ onLanguage: () => { fillPicker(); render(); } });
getJSON("/api/status/").then((data) => { statuses = data.routes || {}; render(); }).catch(() => {}).finally(markReady);
choose_(new URLSearchParams(window.location.search).get("line"));
