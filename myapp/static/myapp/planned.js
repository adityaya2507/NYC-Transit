// /lines/planned/: the MTA's planned service changes on a calendar.
// Filters (dates, line, borough, kind) live in the URL so a view can be shared.
//   /api/planned/?from&to&route&borough&kind&planned_only

import { LINE_ORDER, bullet, el, icon, longName, routeText } from "./components.js";
import { locale, t, tn } from "./i18n.js";
import { getJSON, initShell, markReady } from "./shell.js";
import { kindLabel, range } from "./lines-common.js";
import { addNyIsoDays, nyDate, nyDateText, nyDayKey, nyNoonFromIso, nyParts } from "./ny-time.js";

const $ = (id) => document.getElementById(id);
const MAX_BULLETS_IN_CELL = 6;
let data = null;
let onlyDay = null;
const initial = new URLSearchParams(location.search); // borough/kind options arrive with the first answer

const fromIso = (s) => nyNoonFromIso(s);

function preset(name) {
  const todayIso = nyDayKey();
  if (name === "weekend") {
    const wd = nyParts().weekday;
    const friIso = addNyIsoDays(todayIso, wd === 6 ? -1 : wd === 0 ? -2 : 5 - wd);
    const startIso = friIso < todayIso ? todayIso : friIso;
    return [startIso, addNyIsoDays(friIso, 2)];
  }
  return [todayIso, addNyIsoDays(todayIso, Number(name) - 1)];
}

function readUrl() {
  const p = new URLSearchParams(location.search);
  const [a, b] = preset("14");
  $("pl-from").value = p.get("from") || a;
  $("pl-to").value = p.get("to") || b;
  $("pl-route").value = p.get("route") || "";
  $("pl-borough").value = p.get("borough") || "";
  $("pl-kind").value = p.get("kind") || "";
  $("pl-planned-only").checked = p.get("planned_only") !== "0";
}

function params() {
  const p = new URLSearchParams();
  p.set("from", $("pl-from").value);
  p.set("to", $("pl-to").value);
  for (const [k, id] of [["route", "pl-route"], ["borough", "pl-borough"], ["kind", "pl-kind"]]) {
    const value = $(id).options.length > 1 ? $(id).value : initial.get(k);
    if (value) p.set(k, value);
  }
  p.set("planned_only", $("pl-planned-only").checked ? "1" : "0");
  return p;
}

function fillSelects() {
  const routes = $("pl-route");
  if (routes.options.length === 1) LINE_ORDER.forEach((r) => { const o = el("option", null, longName(r)); o.value = r; routes.append(o); });
  if (!data) return;
  const boroughs = $("pl-borough");
  if (boroughs.options.length === 1) data.boroughs.forEach((b) => { const o = el("option", null, b); o.value = b; boroughs.append(o); });
  const kinds = $("pl-kind");
  if (kinds.options.length === 1) data.kinds.forEach((k) => { const o = el("option", null, kindLabel(k)); o.value = k; kinds.append(o); });
  if (!fillSelects.done) {
    boroughs.value = initial.get("borough") || "";
    kinds.value = initial.get("kind") || "";
    fillSelects.done = true;
  }
}

async function load() {
  const p = params();
  history.replaceState(null, "", `${location.pathname}?${p}`);
  $("pl-list").replaceChildren(el("div", "skeleton lx-skel"));
  try {
    data = await getJSON(`/api/planned/?${p}`);
  } catch (_) {
    $("pl-list").replaceChildren(el("p", "bad", t("lx.loadFailed")));
    return;
  }
  fillSelects();
  render();
  markReady();
}

function render() {
  if (!data) return;
  const affected = new Set(data.entries.flatMap((e) => e.routes));
  $("pl-summary").textContent = data.count
    ? t("pl.summary", { n: data.count, lines: affected.size, from: nyDateText(fromIso(data.from), locale(), { month: "short", day: "numeric" }), to: nyDateText(fromIso(data.to), locale(), { month: "short", day: "numeric" }) })
    : t("pl.none");
  renderCalendar();
  renderList();
}

function renderCalendar() {
  const box = $("pl-calendar");
  const firstKey = data.from;
  const lastKey = data.to;
  const grid = el("div", "pl-grid");
  const weekdays = [];
  for (let i = 0; i < 7; i += 1) weekdays.push(nyDateText(nyDate(2024, 1, 1 + i, 12), locale(), { weekday: "short" }));
  weekdays.forEach((w) => grid.append(el("div", "pl-wd", w)));
  const lead = (nyParts(fromIso(firstKey)).weekday + 6) % 7;
  for (let i = 0; i < lead; i += 1) grid.append(el("div", "pl-cell empty"));
  const todayIso = nyDayKey();
  for (let key = firstKey; key <= lastKey; key = addNyIsoDays(key, 1)) {
    const d = fromIso(key);
    const day = data.days[key] || { count: 0, routes: [] };
    const cell = el("button", `pl-cell${day.count ? " busy" : ""}${key === todayIso ? " today" : ""}${onlyDay === key ? " on" : ""}`);
    cell.type = "button";
    cell.setAttribute("aria-pressed", String(onlyDay === key));
    cell.setAttribute("aria-label", `${nyDateText(d, locale(), { weekday: "long", month: "long", day: "numeric" })}: ${tn("pl.changes", day.count)}`);
    cell.append(el("span", "pl-date", nyDateText(d, locale(), { day: "numeric", ...(nyParts(d).day === 1 || key === firstKey ? { month: "short" } : {}) })));
    if (day.count) {
      const bl = el("span", "pl-bullets");
      day.routes.sort((a, b) => LINE_ORDER.indexOf(a) - LINE_ORDER.indexOf(b)).slice(0, MAX_BULLETS_IN_CELL).forEach((r) => bl.append(bullet(r, "tiny")));
      if (day.routes.length > MAX_BULLETS_IN_CELL) bl.append(el("span", "meta", `+${day.routes.length - MAX_BULLETS_IN_CELL}`));
      cell.append(bl, el("span", "pl-count", String(day.count)));
    }
    cell.addEventListener("click", () => { onlyDay = onlyDay === key ? null : key; render(); $("pl-list").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" }); });
    grid.append(cell);
  }
  box.replaceChildren(grid);
}

function entryCard(e) {
  const card = el("article", `pl-entry ${e.kind}`);
  const head = el("div", "pl-entry-head");
  const lines = el("span", "pl-entry-lines");
  e.routes.forEach((r) => {
    const a = document.createElement("a");
    a.href = `/lines/${r}/`;
    a.append(bullet(r, "small"));
    lines.append(a);
  });
  head.append(lines, el("span", `lx-pill ${e.kind === "station" ? "good" : e.planned ? "planned" : "bad"}`, kindLabel(e.kind)));
  if (e.weekend) head.append(el("span", "pl-flag", t("pl.weekendFlag")));
  if (e.overnight) head.append(el("span", "pl-flag", t("pl.overnightFlag")));
  card.append(head);
  const p = el("p", "pl-entry-text");
  p.append(routeText(e.header));
  card.append(p);
  const when = el("p", "meta");
  when.append(icon("clock"), document.createTextNode(` ${e.open_ended ? t("pl.untilFurther", { start: range(e.start, e.start, locale()).split(" – ")[0] }) : range(e.start, e.end, locale())}`));
  card.append(when);
  if (e.stations.length) {
    const st = el("p", "pl-stations");
    st.append(icon("map-pin"));
    e.stations.slice(0, 8).forEach((s, i) => {
      const a = document.createElement("a");
      a.href = `/station/${encodeURIComponent(s.id)}/`;
      a.textContent = s.name;
      if (i) st.append(document.createTextNode(", "));
      st.append(a);
    });
    if (e.stations.length > 8) st.append(document.createTextNode(` +${e.stations.length - 8}`));
    card.append(st);
  }
  if (e.description) {
    const d = el("details");
    d.append(el("summary", null, t("lp.details")), el("p", "meta lp-desc", e.description));
    card.append(d);
  }
  return card;
}

function renderList() {
  const box = $("pl-list");
  $("pl-clear-day").hidden = !onlyDay;
  const byDay = new Map();
  data.entries.forEach((e) => {
    const f = new Date(e.end);
    const startKey = nyDayKey(e.start);
    const firstKey = data.from;
    const lastKey = e.overnight ? startKey : data.to; // overnight work belongs to the night it starts
    for (let key = startKey > firstKey ? startKey : firstKey; key <= lastKey; key = addNyIsoDays(key, 1)) {
      const [y, m, d] = key.split("-").map(Number);
      if (nyDate(y, m, d, 0, 0, 0) >= f) break;
      if (onlyDay && key !== onlyDay) continue;
      if (!byDay.has(key)) byDay.set(key, []);
      if (!byDay.get(key).some((x) => x.id === e.id)) byDay.get(key).push(e);
    }
  });
  if (!byDay.size) { box.replaceChildren(el("p", "meta pl-empty", t("pl.noneMatch"))); return; }
  const days = [...byDay.keys()].sort();
  box.replaceChildren(...days.map((key) => {
    const sec = el("section", "pl-day");
    const d = fromIso(key);
    sec.append(el("h3", "pl-day-title", nyDateText(d, locale(), { weekday: "long", month: "long", day: "numeric" })));
    byDay.get(key).forEach((e) => sec.append(entryCard(e)));
    return sec;
  }));
}

document.querySelectorAll("#pl-presets button").forEach((b) => b.addEventListener("click", () => {
  const [a, c] = preset(b.dataset.preset);
  $("pl-from").value = a;
  $("pl-to").value = c;
  document.querySelectorAll("#pl-presets button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  onlyDay = null;
  load();
}));
["pl-from", "pl-to", "pl-route", "pl-borough", "pl-kind", "pl-planned-only"].forEach((id) => $(id).addEventListener("change", () => {
  if (id === "pl-from" || id === "pl-to") document.querySelectorAll("#pl-presets button").forEach((x) => x.setAttribute("aria-pressed", "false"));
  onlyDay = null;
  load();
}));
$("pl-clear-day").addEventListener("click", () => { onlyDay = null; render(); });

initShell({ onLanguage: () => { $("pl-kind").replaceChildren($("pl-kind").options[0]); fillSelects(); render(); } });
fillSelects();
readUrl();
load();
