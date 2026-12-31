// /lines/<route>/: one subway line as a live dashboard.
//   header         line identity, status, real numbers about the line right now
//   service now    alerts and planned work (click one to see its stations on the diagram)
//   next trains    departure board for any station, live vs scheduled (line-board.js)
//   live route     schematic with moving trains and service patterns (line-diagram.js)
//   how it runs    trains per hour by pattern, day and time of day (MTA timetable)
//   analytics      our observations + the MTA's official monthly figures (line-analytics.js)
//   accessibility  step-free stations and elevator outages
// Data: /api/lines/<route>/ once (and every 5 min), /api/lines/<route>/live/ every 20 s.

import "./i18n-line.js";
import { DARK_TEXT_LINES, LINE_COLORS, bullet, el, icon, longName, routeText } from "./components.js";
import { isFavorite, loadFavorites, onFavoritesChange, toggleFavorite } from "./favorites.js";
import { duration, getLang, locale, t, tn } from "./i18n.js";
import { nyClockText, nyParts } from "./ny-time.js";
import { enablePush, pushSupport } from "./push.js";
import { getJSON, initShell, markReady, toast } from "./shell.js";
import { category, kindLabel, range, relTime, severityClass, statusLabel, trunkOf } from "./lines-common.js";
import { columnKind, columnState, columnTitle, render as renderDiagram } from "./line-diagram.js";
import { createBoard } from "./line-board.js";
import { createAnalytics } from "./line-analytics.js";

const ROUTE = document.body.dataset.route;
const FULL_REFRESH_MS = 5 * 60 * 1000;
const LIVE_REFRESH_MS = 20 * 1000;
const ANIMATE_MS = 1000;
const STATION_KEY = `nyc-transit-line-station-${ROUTE}`;
const BANDS = ["early", "am_rush", "midday", "pm_rush", "evening"];
const DAY_TYPES = ["weekday", "saturday", "sunday"];
const PLANNED_SOON_MS = 24 * 3600 * 1000;
const $ = (id) => document.getElementById(id);

let data = null;
let live = null;
let clockSkew = 0; // server time - our time, seconds
let signedIn = false;
let diagram = null;
let board = null;
let selectedTrain = null;
let direction = "both";
let patternDay = currentDayType();
let when = { dayType: currentDayType(), band: currentBand(), auto: true };

const color = LINE_COLORS[ROUTE] || "#808183";
const fmtTime = (d) => nyClockText(d, locale());
const pct = (v) => new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: 0 }).format(v);
const num = (v) => new Intl.NumberFormat(locale(), { maximumFractionDigits: 1 }).format(v);
const nowSec = () => Date.now() / 1000 + clockSkew;

function currentDayType(d = new Date()) {
  const wd = nyParts(d).weekday;
  return wd === 6 ? "saturday" : wd === 0 ? "sunday" : "weekday";
}
function currentBand(d = new Date()) {
  const h = nyParts(d).hour;
  return h < 6 ? "early" : h < 10 ? "am_rush" : h < 15 ? "midday" : h < 19 ? "pm_rush" : "evening";
}

// ---------- header ----------

function applyTheme() {
  document.body.style.setProperty("--line", color);
  document.body.classList.toggle("line-dark-text", DARK_TEXT_LINES.includes(ROUTE));
  const meta = document.querySelector('meta[name="theme-color"]');
  if (meta) meta.setAttribute("content", color);
}

function renderHeader() {
  $("lh-bullet").replaceChildren(bullet(ROUTE, "huge"));
  $("lh-title").textContent = longName(ROUTE);
  $("lp-crumb").textContent = longName(ROUTE);
  document.title = `${longName(ROUTE)} · NYC Transit Hub`;
  const trunk = trunkOf(ROUTE);
  $("lh-trunk").textContent = trunk ? t(trunk.name) : "";
  const saved = isFavorite(ROUTE);
  const save = $("lp-save");
  save.replaceChildren(icon("star"), document.createTextNode(t(saved ? "lp.saved" : "lp.save")));
  save.classList.toggle("on", saved);
  save.setAttribute("aria-pressed", String(saved));
  $("lp-alerts").replaceChildren(icon("bell"), document.createTextNode(t("lp.getAlerts")));
  $("lp-map").replaceChildren(icon("map"), document.createTextNode(t("lp.onMap")));
  $("lp-plan").replaceChildren(icon("route"), document.createTextNode(t("lh.plan")));
  if (!data) return;
  const ends = $("lh-ends");
  ends.replaceChildren(el("span", null, data.line.south || ""), icon("arrow-up-down"), el("span", null, data.line.north || ""));
  ends.setAttribute("aria-label", t("lh.ends", { a: data.line.south || "", b: data.line.north || "" }));
  $("lh-boroughs").replaceChildren(...data.boroughs.map((b) => el("span", "lh-chip", b)),
    el("span", "lh-chip ghost", tn("lh.stations", data.stations)));
  renderStatus();
  renderStats();
}

function renderStatus() {
  const status = (live || data).status.status;
  const pill = $("lh-pill");
  pill.className = `lx-pill ${severityClass(category(status))}`;
  pill.textContent = statusLabel(status);
  const sisters = Object.entries((live || data).sister_status || {});
  $("lh-sister").replaceChildren(...sisters.map(([r, s]) => {
    const span = el("span", "lh-sister");
    span.append(bullet(r, "tiny"), document.createTextNode(statusLabel(s)));
    return span;
  }));
  const upd = new Date((live || data).updated);
  if ((live || data).stale) {
    $("lh-updated").replaceChildren(el("span", "lb-dot"), document.createTextNode(t("ld.savedCopy", { time: fmtTime(upd) })));
    return;
  }
  const age = (live || data).live?.feed_age;
  $("lh-updated").replaceChildren(el("span", `lb-dot${age != null ? " live" : ""}`),
    document.createTextNode(age != null ? t("lh.updatedLive", { time: fmtTime(upd), sec: age }) : t("lx.updated", { time: fmtTime(upd) })));
}

function scheduledEvery() {
  const sp = data.patterns;
  if (!sp) return null;
  const key = `${currentDayType()}:${currentBand()}`;
  const byDir = { N: 0, S: 0 };
  sp.patterns.forEach((p) => { byDir[p.dir] = (byDir[p.dir] || 0) + (p.per_hour[key] || 0); });
  const tph = Math.max(byDir.N, byDir.S);
  return tph ? 60 / tph : 0;
}

function stat(value, label, note, cls = "") {
  const d = el("div", `lh-stat ${cls}`);
  d.append(el("strong", null, value), el("span", null, label));
  if (note) d.append(el("small", null, note));
  return d;
}

function renderStats() {
  const l = (live || data).live || {};
  const tiles = [];
  if (l.trains) {
    const v = el("span", "lh-trains");
    v.append(icon("arrow-up"), document.createTextNode(String(l.trains.N)), icon("arrow-down"), document.createTextNode(String(l.trains.S)));
    const s = stat("", t("lh.trainsNow"), t("lh.trainsNote"));
    s.firstChild.append(v);
    tiles.push(s);
  } else tiles.push(stat("–", t("lh.trainsNow"), t("trains.unavailable")));
  const every = scheduledEvery();
  tiles.push(stat(every === null ? "–" : every === 0 ? t("lh.noTrains") : t("lh.every", { n: num(every) }), t("lh.scheduled"),
    `${t(`lp.${currentDayType() === "weekday" ? "weekday" : currentDayType()}`)} · ${t(`band.${currentBand()}`)}`));
  tiles.push(stat(l.gap_min != null ? t("la.minShort", { n: num(l.gap_min) }) : "–", t("lh.gap"), l.gap_min != null ? t("lh.gapNote") : t("lh.gapNone")));
  tiles.push(stat(l.on_time != null ? pct(l.on_time) : "–", t("lh.onTime"),
    l.on_time != null ? tn("lh.matched", l.matched) : t("lh.onTimeNone")));
  const active = ((live || data).alerts || []).filter((a) => a.type !== "Station Notice" && !String(a.type).startsWith("Planned"));
  tiles.push(stat(String(active.length), t("lh.disruptions"), tn("lh.plannedSoon", new Set(data.planned.map((p) => p.id)).size), active.length ? "bad" : ""));
  const off = data.official;
  tiles.push(stat(off?.cjtp != null ? pct(off.cjtp) : "–", t("lh.official"), off?.cjtp != null ? t("lh.officialNote", { n: off.months }) : t("la.officialLoading")));
  $("lh-stats").replaceChildren(...tiles);
}

// ---------- service now ----------

function alertItem(a, planned = false) {
  const li = el("li", `lp-alert ${planned ? "planned" : severityClass(category(a.type))}`);
  const head = el("div", "lp-alert-head");
  head.append(el("strong", null, planned ? kindLabel(a.kind) : statusLabel(a.type || "Service Change")));
  if (planned) head.append(el("span", "meta", range(a.start, a.end, locale())));
  else if (a.start) head.append(el("span", "meta", t("lx.since", { when: relTime(a.start, locale()) })));
  const p = el("p");
  p.append(routeText(a.header));
  li.append(head, p);
  const ids = planned ? (a.stations || []).map((s) => s.id) : a.stations || [];
  if (ids.length && diagram) {
    const show = el("button", "text-btn lp-show", tn("ld.showStations", ids.length));
    show.type = "button";
    show.addEventListener("click", () => { location.hash = "live-box"; ids.forEach((id) => diagram.scrollToStation(id)); diagram.rowOf(ids[0])?.scrollIntoView({ behavior: "smooth", block: "center" }); });
    li.append(show);
  }
  if (a.description) {
    const more = el("details");
    more.append(el("summary", null, t("lp.details")), el("p", "meta lp-desc", a.description));
    li.append(more);
  }
  return li;
}

function renderNow() {
  const parts = [];
  const real = ((live || data).alerts || []).filter((a) => a.type !== "Station Notice");
  if (!real.length) {
    const ok = el("p", "lp-ok");
    ok.append(icon("circle-check"), document.createTextNode(t("lp.allGood")));
    parts.push(ok);
  } else {
    const list = el("ul", "lp-alerts");
    real.forEach((a) => list.append(alertItem(a)));
    parts.push(list);
  }
  const head = el("div", "lp-sub-head");
  head.append(el("h3", null, t("lp.plannedNext")));
  const cal = document.createElement("a");
  cal.className = "text-btn";
  cal.href = `/lines/planned/?route=${ROUTE}`;
  cal.textContent = t("lp.calendar");
  head.append(cal);
  parts.push(head);
  if (!data.planned.length) parts.push(el("p", "meta", t("lp.noPlanned")));
  else {
    const list = el("ul", "lp-alerts");
    const byId = new Map();
    data.planned.forEach((a) => { if (!byId.has(a.id)) byId.set(a.id, []); byId.get(a.id).push(a); });
    [...byId.values()].slice(0, 6).forEach((times) => {
      const item = alertItem(times[0], true);
      if (times.length > 1) item.querySelector(".lp-alert-head .meta").append(document.createTextNode(` · ${tn("lp.moreTimes", times.length - 1)}`));
      list.append(item);
    });
    parts.push(list);
    if (byId.size > 6) parts.push(el("p", "meta", tn("lh.morePlanned", byId.size - 6)));
  }
  $("lp-now").replaceChildren(...parts);
}

// ---------- live route ----------

function affectedSets() {
  const now = Date.now();
  const affected = new Set(((live || data).alerts || []).filter((a) => a.type !== "Station Notice").flatMap((a) => a.stations || []));
  const soon = new Set(data.planned.filter((p) => Date.parse(p.start) - now < PLANNED_SOON_MS).flatMap((p) => (p.stations || []).map((s) => s.id)));
  return { affected, soon };
}

function controls() {
  const dir = $("ld-dir");
  dir.setAttribute("aria-label", t("ld.direction"));
  dir.replaceChildren(...[["both", t("ld.bothWays")], ["N", data.line.north], ["S", data.line.south]].map(([v, label]) => {
    const b = el("button", null);
    b.type = "button";
    if (v !== "both") b.append(icon(v === "N" ? "arrow-up" : "arrow-down"));
    b.append(document.createTextNode(label || v));
    b.setAttribute("aria-pressed", String(direction === v));
    b.addEventListener("click", () => { direction = v; diagram?.setDirection(v); controls(); renderPanel(); });
    return b;
  }));
  const day = $("ld-day");
  day.setAttribute("aria-label", t("ld.day"));
  day.replaceChildren(...[["now", t("ld.now")], ...DAY_TYPES.map((d) => [d, t(`lp.${d}`)])].map(([v, label]) => {
    const b = el("button", null, label);
    b.type = "button";
    b.setAttribute("aria-pressed", String(v === "now" ? when.auto : !when.auto && when.dayType === v));
    b.addEventListener("click", () => {
      when = v === "now" ? { dayType: currentDayType(), band: currentBand(), auto: true } : { ...when, dayType: v, auto: false };
      applyWhen();
    });
    return b;
  }));
  const band = $("ld-band");
  band.setAttribute("aria-label", t("ld.band"));
  band.replaceChildren(...BANDS.map((b) => { const o = el("option", null, t(`band.${b}`)); o.value = b; return o; }));
  band.value = when.band;
  band.onchange = () => { when = { ...when, band: band.value, auto: false }; applyWhen(); };
}

function applyWhen() {
  diagram?.setTime(when.dayType, when.band);
  controls();
  renderLegend();
}

function renderLegend() {
  const d = data.diagram;
  const box = $("ld-legend");
  if (!d) { box.replaceChildren(); return; }
  const parts = [];
  if (d.columns.length) {
    const ul = el("ul", "ld-cols-legend");
    d.columns.forEach((c) => {
      const s = columnState(c, when.dayType, when.band);
      const li = el("li", s.running ? "" : "off");
      const name = el("span", "ld-col-name");
      name.append(bullet(c.route, "small"), el("b", null, t(`ld.kind.${columnKind(c)}`)));
      li.append(name, el("span", "meta", columnTitle(c).split(" · ").slice(1).join(" · ")));
      li.append(el("span", "ld-col-rate", s.running ? t("lp.perHour", { n: num(s.perHour) }) : t("ld.notRunning")));
      if (c.off_route.length) li.append(el("span", "meta ld-off", t("ld.offRoute", { places: c.off_route.slice(0, 4).join(", ") })));
      ul.append(li);
    });
    parts.push(ul);
    if (d.more_columns) parts.push(el("p", "meta", tn("ld.moreColumns", d.more_columns)));
  } else if (!d.timetable) parts.push(el("p", "meta", t("lp.timetableLoading")));
  const keys = el("ul", "ld-keys");
  [["ld-k-stop", t("ld.kStop")], ["ld-k-pass", t("ld.kPass")], ["ld-k-xfer", t("ld.kXfer")], ["ld-k-affected", t("ld.affected")], ["ld-k-train", t("ld.kTrain")], ["ld-k-late", t("ld.kLate")]]
    .forEach(([cls, label]) => { const li = el("li"); li.append(el("span", `ld-k ${cls}`), document.createTextNode(label)); keys.append(li); });
  parts.push(keys, el("p", "meta", t("lp.trainsNote")));
  box.replaceChildren(...parts);
}

function buildDiagram() {
  const d = data.diagram;
  if (!d) { $("ld-mount").replaceChildren(el("p", "meta", t("lp.timetableLoading"))); return; }
  const { affected, soon } = affectedSets();
  $("ld-intro").textContent = t("ld.intro", { n: d.rows.length, from: data.line.north, to: data.line.south });
  diagram = renderDiagram($("ld-mount"), {
    route: ROUTE, data: d, dayType: when.dayType, band: when.band, direction, affected, plannedSoon: soon,
    onStation: (id) => { board?.setStation(id); saveStation(id); $("dep-box").scrollIntoView({ behavior: "smooth", block: "start" }); },
    onTrain: (train) => selectTrain(train?.id),
  });
  diagram.setTrains((live || data).trains || [], nowSec());
  diagram.select(selectedTrain);
  controls();
  renderLegend();
}

function selectTrain(id) {
  selectedTrain = selectedTrain === id ? null : id;
  diagram?.select(selectedTrain);
  renderPanel();
  document.body.classList.toggle("tp-open", Boolean(selectedTrain));
}

function trains() {
  return ((live || data).trains || []).filter((tr) => direction === "both" || tr.dir === direction);
}

function delayChip(train) {
  if (train.punctuality === "late") return el("span", "lb-delay late", t("ld.lateBy", { min: Math.round(train.delay / 60) }));
  if (train.punctuality === "early") return el("span", "lb-delay early", t("ld.earlyBy", { min: Math.round(-train.delay / 60) }));
  if (train.punctuality === "on_time") return el("span", "lb-delay ok", t("ld.onTime"));
  return el("span", "lb-delay unknown", t("ld.noSchedule"));
}

function renderPanel() {
  const body = $("tp-body");
  const list = (live || data).trains;
  if (list === null || list === undefined) { body.replaceChildren(el("p", "meta", t("trains.unavailable"))); $("tp-title").textContent = t("tp.title"); return; }
  const train = list.find((x) => x.id === selectedTrain);
  if (!train) {
    $("tp-title").textContent = t("tp.title");
    const rowsOrder = new Map((data.diagram?.rows || []).map((r, i) => [r.id, i]));
    const groups = ["N", "S"].filter((d) => direction === "both" || d === direction).map((dir) => {
      const sec = el("div", "tp-group");
      const h = el("h3");
      h.append(icon(dir === "N" ? "arrow-up" : "arrow-down"), document.createTextNode(t("lp.toward", { place: dir === "N" ? data.line.north : data.line.south })));
      sec.append(h);
      const mine = list.filter((x) => x.dir === dir).sort((a, b) => (rowsOrder.get(a.next.id) ?? 0) - (rowsOrder.get(b.next.id) ?? 0));
      if (!mine.length) sec.append(el("p", "meta", t("lp.noTrains")));
      const ul = el("ul", "tp-list");
      mine.forEach((x) => {
        const li = el("li");
        const b = el("button", "tp-item");
        b.type = "button";
        b.append(bullet(x.route, "tiny"));
        const txt = el("span", "tp-item-txt");
        txt.append(el("span", null, x.status === "at_station" ? t("trains.atStation", { place: x.next.name }) : t("lp.nextStop", { place: x.next.name })),
          el("small", "meta", t("tp.to", { place: x.toward })));
        b.append(txt, x.punctuality ? delayChip(x) : "");
        b.addEventListener("click", () => { selectTrain(x.id); diagram?.rowOf(x.next.id)?.scrollIntoView({ behavior: "smooth", block: "center" }); });
        li.append(b);
        ul.append(li);
      });
      sec.append(ul);
      return sec;
    });
    body.replaceChildren(el("p", "meta", t("tp.hint")), ...groups);
    return;
  }
  $("tp-title").textContent = t("trains.title", { line: train.route, place: train.toward });
  const parts = [];
  const top = el("div", "tp-top");
  top.append(bullet(train.route, "large"));
  const info = el("div", "tp-info");
  const dirLine = el("span", "tp-dir");
  dirLine.append(icon(train.dir === "N" ? "arrow-up" : "arrow-down"), document.createTextNode(t(train.dir === "N" ? "tp.north" : "tp.south")));
  if (train.express) dirLine.append(document.createTextNode(` · ${t("trains.express")}`));
  info.append(dirLine);
  top.append(info);
  const close = el("button", "icon-btn tp-close");
  close.type = "button";
  close.setAttribute("aria-label", t("tp.close"));
  close.append(icon("x"));
  close.addEventListener("click", () => selectTrain(null));
  top.append(close);
  parts.push(top);
  const now = nowSec();
  const status = el("p", "tp-status");
  if (train.status === "at_station") status.append(document.createTextNode(t("trains.atStation", { place: train.next.name })));
  else if (train.prev) status.append(document.createTextNode(t("trains.between", { a: train.prev.name, b: train.next.name })));
  else status.append(document.createTextNode(t("lp.nextStop", { place: train.next.name })));
  parts.push(status);
  const facts = el("div", "tp-facts");
  const mins = Math.max(0, Math.round((train.next.at - now) / 60));
  facts.append(stat(mins ? t("la.minShort", { n: mins }) : t("arrivals.now"), t("tp.toNext", { place: train.next.name })));
  const last = train.upcoming[train.upcoming.length - 1];
  facts.append(stat(String(train.remaining), t("tp.stopsLeft"), last && train.remaining <= train.upcoming.length ? t("tp.arrives", { time: fmtTime(new Date(last.at * 1000)) }) : ""));
  const chip = delayChip(train);
  const delayBox = el("div", "lh-stat");
  delayBox.append(el("strong", null, ""), el("span", null, t("tp.vsSchedule")));
  delayBox.firstChild.append(chip);
  if (train.scheduled_next) delayBox.append(el("small", null, t("tp.schedNext", { time: fmtTime(new Date(train.scheduled_next * 1000)), place: train.next.name })));
  facts.append(delayBox);
  parts.push(facts);
  const ol = el("ol", "tp-stops");
  train.upcoming.forEach((s, i) => {
    const li = el("li", i === 0 ? "next" : "");
    const a = el("button", "tp-stop");
    a.type = "button";
    a.append(el("span", "tp-stop-name", s.name), el("span", "tp-stop-time", fmtTime(new Date(s.at * 1000))));
    a.title = t("ld.departuresAt", { place: s.name });
    a.addEventListener("click", () => { board?.setStation(s.id); saveStation(s.id); $("dep-box").scrollIntoView({ behavior: "smooth" }); });
    li.append(a);
    ol.append(li);
  });
  parts.push(el("h3", null, t("trains.next")), ol);
  if (train.remaining > train.upcoming.length) parts.push(el("p", "meta", tn("tp.moreStops", train.remaining - train.upcoming.length)));
  const note = el("p", "meta", train.stale ? t("trains.stale", { min: 3 }) : t("trains.estimated"));
  parts.push(note);
  body.replaceChildren(...parts);
}

function animate() {
  if (!document.hidden && diagram) diagram.place(nowSec());
}

// ---------- how it runs ----------

function renderPatterns() {
  const box = $("lp-patterns");
  document.querySelectorAll("#lp-daytype button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.day === patternDay)));
  if (!data.patterns) { box.replaceChildren(el("p", "meta", t("lp.timetableLoading"))); return; }
  const pats = data.patterns.patterns.filter((p) => BANDS.some((b) => p.per_hour[`${patternDay}:${b}`]));
  if (!pats.length) { box.replaceChildren(el("p", "meta", t("lp.noService"))); return; }
  const table = el("table", "lp-table");
  const head = el("tr");
  head.append(el("th", null, t("lp.pattern")));
  BANDS.forEach((b) => head.append(el("th", null, t(`band.${b}`))));
  table.append(head);
  const max = Math.max(...pats.flatMap((p) => BANDS.map((b) => p.per_hour[`${patternDay}:${b}`] || 0)));
  pats.forEach((p) => {
    const tr = el("tr");
    const th = el("th", "lp-pat");
    const name = el("div", "lp-pat-name");
    name.append(el("span", `lp-kind ${p.express ? "express" : "local"}`, t(p.express ? "lp.express" : "lp.local")));
    name.append(icon(p.dir === "N" ? "arrow-up" : "arrow-down"));
    name.append(document.createTextNode(` ${p.from.name} → ${p.to.name}`));
    th.append(name, el("span", "meta", t("lp.patMeta", { stops: p.stops, dur: duration(p.minutes) })));
    if (p.skipped_count) {
      const d = el("details", "lp-skips");
      d.append(el("summary", null, tn("lp.skips", p.skipped_count)), el("p", "meta", p.skipped.map((s) => s.name).join(" · ")));
      th.append(d);
    }
    tr.append(th);
    BANDS.forEach((b) => {
      const v = p.per_hour[`${patternDay}:${b}`];
      const td = el("td", v ? "" : "none", v ? t("lp.perHour", { n: v }) : "—");
      if (v) td.style.setProperty("--a", `${Math.round(10 + (v / max) * 40)}%`);
      tr.append(td);
    });
    table.append(tr);
  });
  const wrap = el("div", "lp-table-wrap");
  wrap.append(table);
  box.replaceChildren(wrap, el("p", "meta", t("lp.patternsNote")));
}

// ---------- accessibility ----------

function renderAccess() {
  const rows = data.diagram?.rows || [];
  const mine = rows.filter((r) => r.routes.includes(ROUTE));
  const free = mine.filter((r) => r.ada === "full");
  const partial = mine.filter((r) => r.ada === "partial");
  const box = $("lp-access");
  const meter = el("div", "lp-meter");
  const bar = el("span", "lp-meter-fill");
  bar.style.setProperty("--w", `${mine.length ? (free.length / mine.length) * 100 : 0}%`);
  meter.append(bar);
  const out = data.elevators.filter((o) => !o.upcoming && o.type === "Elevator");
  const parts = [el("p", null, t("lp.stepFree", { n: free.length, total: mine.length })), meter];
  if (partial.length) parts.push(el("p", "meta", tn("lh.partial", partial.length)));
  if (!out.length) parts.push(el("p", "good", t("lp.elevatorsOk")));
  else {
    const list = el("ul", "lp-outages");
    out.forEach((o) => {
      const li = el("li");
      li.append(icon("triangle-alert"), el("span", null, `${o.station}: ${o.serving || o.equipment}`));
      list.append(li);
    });
    parts.push(el("p", "bad", tn("lx.elevatorsOut", out.length)), list);
  }
  if (free.length) {
    const d = el("details", "lp-free");
    d.append(el("summary", null, t("lh.freeList")));
    const ul = el("ul", "lp-free-list");
    free.forEach((r) => {
      const li = el("li");
      const a = document.createElement("a");
      a.href = `/station/${encodeURIComponent(r.id)}/`;
      a.textContent = r.name;
      li.append(a);
      ul.append(li);
    });
    d.append(ul);
    parts.push(d);
  }
  box.replaceChildren(...parts);
}

// ---------- departures ----------

function saveStation(id) {
  try { localStorage.setItem(STATION_KEY, id); } catch (_) {}
}

function startBoard() {
  if (board || !data.diagram) return;
  const stations = data.diagram.rows.map((r) => ({ id: r.id, name: r.name }));
  let saved = null;
  try { saved = localStorage.getItem(STATION_KEY); } catch (_) {}
  const ids = new Set(stations.map((s) => s.id));
  const busiest = [...data.diagram.rows].sort((a, b) => b.transfers.length - a.transfers.length)[0]?.id;
  board = createBoard({ route: ROUTE, mount: $("lp-departures"), stations, initial: saved && ids.has(saved) ? saved : busiest, onStation: saveStation });
}

// ---------- loading ----------

async function loadAll() {
  try {
    data = await getJSON(`/api/lines/${encodeURIComponent(ROUTE)}/`, { timeout: 30000 });
    if (data.stale) data.trains = null; // a saved copy (offline): old train positions would mislead
  } catch (err) {
    if (!data) $("lp-now").replaceChildren(el("p", "bad", t("lx.loadFailed")));
    return;
  }
  live = null;
  renderHeader();
  renderNow();
  buildDiagram();
  renderPanel();
  renderPatterns();
  renderAccess();
  startBoard();
  markReady();
}

async function loadLive() {
  if (!data) return;
  try {
    const fresh = await getJSON(`/api/lines/${encodeURIComponent(ROUTE)}/live/`, { retries: 0 });
    if (fresh.stale) { fresh.trains = null; fresh.live = {}; } // saved copy while offline: nothing in it is live
    else clockSkew = fresh.now - Date.now() / 1000;
    live = fresh;
  } catch (_) {
    return;
  }
  renderStatus();
  renderStats();
  diagram?.setTrains(live.trains || [], nowSec());
  const { affected, soon } = affectedSets();
  diagram?.applyAlerts(affected, soon);
  if (selectedTrain && !(live.trains || []).some((x) => x.id === selectedTrain)) selectedTrain = null;
  diagram?.select(selectedTrain);
  renderPanel();
}

$("lp-save").addEventListener("click", async () => {
  if (!signedIn) { toast(t("lx.signInToSave")); return; }
  try { await toggleFavorite(ROUTE); } catch (err) { toast(err.message); }
});
$("lp-alerts").addEventListener("click", async () => {
  if (!signedIn) { toast(t("lp.signInForAlerts")); return; }
  try {
    const support = await pushSupport();
    if (support !== "ok") { toast(t(support === "ios-install" ? "lp.pushInstall" : "lp.pushUnsupported")); return; }
    if (!isFavorite(ROUTE)) await toggleFavorite(ROUTE);
    await enablePush(getLang());
    toast(t("lp.alertsOn", { line: longName(ROUTE) }));
  } catch (err) {
    toast(err.name === "NotAllowedError" ? t("lp.pushBlocked") : err.message);
  }
});
document.querySelectorAll("#lp-daytype button").forEach((b) => b.addEventListener("click", () => { patternDay = b.dataset.day; renderPatterns(); }));
document.addEventListener("keydown", (e) => { if (e.key === "Escape" && selectedTrain) selectTrain(null); });
onFavoritesChange(renderHeader);

let analyticsStarted = false;
const analytics = createAnalytics({ route: ROUTE, mount: $("la-mount"), periodGroup: $("la-period") });
// Analytics are below the fold: load them when they're about to be seen.
const lazy = new IntersectionObserver((entries) => {
  if (entries.some((e) => e.isIntersecting)) { lazy.disconnect(); analyticsStarted = true; analytics.load(); }
}, { rootMargin: "400px" });
lazy.observe($("rel-box"));

initShell({
  onLanguage: () => {
    renderHeader();
    if (data) { renderNow(); buildDiagram(); renderPanel(); renderPatterns(); renderAccess(); board?.redraw(); }
    if (analyticsStarted) analytics.load();
  },
  onUser: (user) => { signedIn = Boolean(user); loadFavorites(signedIn).catch(() => {}); renderHeader(); },
});
applyTheme();
renderHeader();
loadAll();
setInterval(() => { if (!document.hidden) loadAll(); }, FULL_REFRESH_MS);
setInterval(() => { if (!document.hidden) loadLive(); }, LIVE_REFRESH_MS);
setInterval(animate, ANIMATE_MS);
setInterval(() => { if (selectedTrain && !document.hidden) renderPanel(); }, 15000);
document.addEventListener("visibilitychange", () => { if (!document.hidden) loadLive(); });
