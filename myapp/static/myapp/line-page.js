// /lines/<route>/: one subway line. Status and alerts, planned work, directions with the
// trains on the line right now, next trains at any of its stations, how it runs (express /
// local patterns from the MTA timetable), every stop, accessibility and reliability history.
//   /api/lines/<route>/      everything about the line in one request (refreshed every 60 s)
//   /api/arrivals/?station=  next trains at the chosen station (every 30 s)
//   /api/reliability/        history (line vs network)

import { DARK_TEXT_LINES, LINE_COLORS, bullet, el, icon, longName, routeText } from "./components.js";
import { isFavorite, loadFavorites, onFavoritesChange, toggleFavorite } from "./favorites.js";
import { getLang, locale, t, tn } from "./i18n.js";
import { enablePush, pushSupport } from "./push.js";
import { getJSON, initShell, markReady, toast } from "./shell.js";
import { lineChart } from "./charts.js";
import { category, kindLabel, range, relTime, severityClass, statusLabel, trunkOf } from "./lines-common.js";

const ROUTE = document.body.dataset.route;
const REFRESH_MS = 60 * 1000;
const DEPARTURES_MS = 30 * 1000;
const TICK_MS = 10 * 1000;
const STATION_KEY = `nyc-transit-line-station-${ROUTE}`;
const BANDS_SHOWN = ["early", "am_rush", "midday", "pm_rush", "evening"];
const MAX_TRAINS_LISTED = 6;
const $ = (id) => document.getElementById(id);

let data = null;
let arrivals = null;
let signedIn = false;
let dayType = ["saturday", "sunday"][[6, 0].indexOf(new Date().getDay())] || "weekday";
let relDays = 7;

const fmtTime = (d) => d.toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });
const pct = (v) => new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: v < 0.1 ? 1 : 0 }).format(v);

function currentBand() {
  const h = new Date().getHours();
  return h < 6 ? "early" : h < 10 ? "am_rush" : h < 15 ? "midday" : h < 19 ? "pm_rush" : "evening";
}

function renderHero() {
  const color = LINE_COLORS[ROUTE] || "#808183";
  $("lp-hero").style.setProperty("--line", color);
  $("lp-hero").classList.toggle("dark-text", DARK_TEXT_LINES.includes(ROUTE));
  $("lp-bullet").replaceChildren(bullet(ROUTE, "huge"));
  $("lp-title").textContent = longName(ROUTE);
  $("lp-crumb").textContent = longName(ROUTE);
  document.title = `${longName(ROUTE)} · NYC Transit Hub`;
  const trunk = trunkOf(ROUTE);
  $("lp-trunk").textContent = trunk ? t(trunk.name) : "";
  const saved = isFavorite(ROUTE);
  const save = $("lp-save");
  save.replaceChildren(icon("star"), document.createTextNode(t(saved ? "lp.saved" : "lp.save")));
  save.classList.toggle("on", saved);
  save.setAttribute("aria-pressed", String(saved));
  $("lp-alerts").replaceChildren(icon("bell"), document.createTextNode(t("lp.getAlerts")));
  $("lp-map").replaceChildren(icon("map"), document.createTextNode(t("lp.onMap")));
  if (!data) return;
  const cat = category(data.status.status);
  const pill = $("lp-pill");
  pill.className = `lx-pill ${severityClass(cat)}`;
  pill.textContent = statusLabel(data.status.status);
  $("lp-updated").textContent = t("lx.updated", { time: fmtTime(new Date(data.updated)) });
}

function alertItem(a, planned = false) {
  const li = el("li", `lp-alert ${planned ? "planned" : severityClass(category(a.type))}`);
  const head = el("div", "lp-alert-head");
  head.append(el("strong", null, planned ? kindLabel(a.kind) : statusLabel(a.type || "Service Change")));
  if (planned) head.append(el("span", "meta", range(a.start, a.end, locale())));
  else if (a.start) head.append(el("span", "meta", t("lx.since", { when: relTime(a.start, locale()) })));
  const p = el("p");
  p.append(routeText(a.header));
  li.append(head, p);
  if (a.description) {
    const more = el("details");
    more.append(el("summary", null, t("lp.details")), el("p", "meta lp-desc", a.description));
    li.append(more);
  }
  return li;
}

function renderNow() {
  const box = $("lp-now");
  const parts = [];
  const real = data.alerts.filter((a) => a.type !== "Station Notice");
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
    // One entry per alert (many repeat nightly), with how many more times it happens.
    const list = el("ul", "lp-alerts");
    const byId = new Map();
    data.planned.forEach((a) => { if (!byId.has(a.id)) byId.set(a.id, []); byId.get(a.id).push(a); });
    [...byId.values()].slice(0, 8).forEach((times) => {
      const item = alertItem(times[0], true);
      if (times.length > 1) item.querySelector(".lp-alert-head .meta").append(document.createTextNode(` · ${tn("lp.moreTimes", times.length - 1)}`));
      list.append(item);
    });
    parts.push(list);
  }
  box.replaceChildren(...parts);
}

function waitFor(direction) {
  const w = data.patterns?.scheduled_wait_min?.[direction]?.[`${dayType}:${currentBand()}`];
  return w === undefined ? null : w;
}

function renderDirections() {
  const box = $("lp-directions");
  const ends = { N: data.line.north, S: data.line.south };
  const cards = ["N", "S"].map((dir) => {
    const card = el("article", "lp-dir");
    const head = el("div", "lp-dir-head");
    head.append(icon(dir === "N" ? "arrow-up" : "arrow-down"));
    head.append(el("strong", null, t("lp.toward", { place: ends[dir] || "" })));
    card.append(head);
    const wait = waitFor(dir);
    const trains = (data.trains || []).filter((tr) => tr.dir === dir);
    const facts = el("div", "lp-dir-facts");
    facts.append(fact(data.trains === null ? "–" : String(trains.length), t("lp.trainsNow")));
    facts.append(fact(wait === null ? "–" : t("lx.an.minutes", { n: wait }), t("lp.schedWait")));
    card.append(facts);
    if (trains.length) {
      const list = el("ul", "lp-trains");
      trains.slice(0, MAX_TRAINS_LISTED).forEach((tr) => {
        const li = el("li");
        const at = new Date(tr.next.at * 1000);
        li.append(el("span", `lp-train-dot${tr.stale ? " stale" : ""}`));
        li.append(el("span", null, tr.status === "at_station" ? t("trains.atStation", { place: tr.next.name }) : t("lp.nextStop", { place: tr.next.name })));
        li.append(el("span", "meta", fmtTime(at)));
        list.append(li);
      });
      if (trains.length > MAX_TRAINS_LISTED) list.append(el("li", "meta", t("lp.moreTrains", { n: trains.length - MAX_TRAINS_LISTED })));
      card.append(list);
    } else if (data.trains !== null) card.append(el("p", "meta", t("lp.noTrains")));
    return card;
  });
  box.replaceChildren(...cards);
}

const fact = (value, label) => {
  const d = el("div", "lp-fact");
  d.append(el("strong", null, value), el("span", null, label));
  return d;
};

function renderPatterns() {
  const box = $("lp-patterns");
  document.querySelectorAll("#lp-daytype button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.day === dayType)));
  if (!data.patterns) { box.replaceChildren(el("p", "meta", t("lp.timetableLoading"))); return; }
  const pats = data.patterns.patterns.filter((p) => BANDS_SHOWN.some((b) => p.per_hour[`${dayType}:${b}`]));
  if (!pats.length) { box.replaceChildren(el("p", "meta", t("lp.noService"))); return; }
  const table = el("table", "lp-table");
  const head = el("tr");
  head.append(el("th", null, t("lp.pattern")));
  BANDS_SHOWN.forEach((b) => head.append(el("th", null, t(`band.${b}`))));
  table.append(head);
  pats.forEach((p) => {
    const tr = el("tr");
    const th = el("th", "lp-pat");
    const name = el("div", "lp-pat-name");
    name.append(el("span", `lp-kind ${p.express ? "express" : "local"}`, t(p.express ? "lp.express" : "lp.local")));
    name.append(document.createTextNode(` ${p.from.name} → ${p.to.name}`));
    th.append(name, el("span", "meta", t("lp.patMeta", { stops: p.stops, min: p.minutes })));
    if (p.skipped_count) {
      const d = el("details", "lp-skips");
      d.append(el("summary", null, tn("lp.skips", p.skipped_count)), el("p", "meta", p.skipped.map((s) => s.name).join(" · ")));
      th.append(d);
    }
    tr.append(th);
    BANDS_SHOWN.forEach((b) => {
      const v = p.per_hour[`${dayType}:${b}`];
      tr.append(el("td", v ? "" : "none", v ? t("lp.perHour", { n: v }) : "—"));
    });
    table.append(tr);
  });
  const wrap = el("div", "lp-table-wrap");
  wrap.append(table);
  box.replaceChildren(wrap, el("p", "meta", t("lp.patternsNote")));
}

function renderRoute() {
  const stops = data.line.stops || [];
  const alerted = new Set(data.planned.filter((a) => new Date(a.start) <= new Date(Date.now() + 86400000)).flatMap((a) => a.stations.map((s) => s.id)));
  $("lp-route-meta").textContent = t("lp.routeMeta", { n: stops.length, from: data.line.south, to: data.line.north });
  const list = $("lp-route");
  list.style.setProperty("--line", LINE_COLORS[ROUTE] || "#808183");
  list.replaceChildren(...[...stops].reverse().map((s) => stopItem(s, alerted)));
  const branches = $("lp-branches");
  branches.replaceChildren(...(data.line.branches || []).map((b) => {
    const sec = el("details", "lp-branch");
    sec.append(el("summary", null, t("lp.branch", { place: b.toward, n: b.stops.length })));
    const ol = el("ol", "lp-route");
    ol.style.setProperty("--line", LINE_COLORS[ROUTE] || "#808183");
    b.stops.forEach((s) => ol.append(stopItem(s, alerted)));
    sec.append(ol);
    return sec;
  }));
}

function stopItem(s, alerted) {
  const li = el("li", `lp-stop${alerted.has(s.id) ? " alerted" : ""}`);
  const a = document.createElement("a");
  a.href = `/station/${encodeURIComponent(s.id)}/`;
  a.textContent = s.name;
  li.append(el("span", "lp-stop-dot"), a);
  const extra = el("span", "lp-stop-extra");
  if (s.step_free) {
    const acc = icon("accessibility");
    acc.setAttribute("aria-hidden", "false");
    acc.setAttribute("role", "img");
    acc.setAttribute("aria-label", t("access.full"));
    extra.append(acc);
  }
  (s.lines || []).filter((r) => r !== ROUTE).slice(0, 6).forEach((r) => extra.append(bullet(r, "tiny")));
  if (alerted.has(s.id)) {
    const warn = icon("triangle-alert");
    warn.setAttribute("aria-hidden", "false");
    warn.setAttribute("role", "img");
    warn.setAttribute("aria-label", t("lp.stopPlanned"));
    extra.append(warn);
  }
  li.append(extra);
  return li;
}

function renderAccess() {
  const stops = data.line.stops || [];
  const free = stops.filter((s) => s.step_free).length;
  const box = $("lp-access");
  const meter = el("div", "lp-meter");
  const bar = el("span", "lp-meter-fill");
  bar.style.setProperty("--w", `${stops.length ? (free / stops.length) * 100 : 0}%`);
  meter.append(bar);
  const out = data.elevators.filter((o) => !o.upcoming && o.type === "Elevator");
  const parts = [el("p", null, t("lp.stepFree", { n: free, total: stops.length })), meter];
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
  box.replaceChildren(...parts);
}

// ---------- next trains at a station ----------

function fillStations() {
  const select = $("lp-station");
  if (select.options.length) return;
  const stops = [...(data.line.stops || []), ...(data.line.branches || []).flatMap((b) => b.stops)];
  const seen = new Set();
  stops.forEach((s) => {
    if (seen.has(s.id)) return;
    seen.add(s.id);
    const o = el("option", null, s.name);
    o.value = s.id;
    select.append(o);
  });
  let saved = null;
  try { saved = localStorage.getItem(STATION_KEY); } catch (_) {}
  select.value = saved && seen.has(saved) ? saved : stops[Math.floor(stops.length / 2)]?.id || "";
}

async function loadDepartures() {
  const id = $("lp-station").value;
  if (!id) return;
  try {
    arrivals = await getJSON(`/api/arrivals/?station=${encodeURIComponent(id)}`, { retries: 0 });
    renderDepartures();
  } catch (_) {
    $("lp-departures").replaceChildren(el("p", "meta", t("arrivals.unavailable")));
  }
}

function renderDepartures() {
  if (!arrivals) return;
  const box = $("lp-departures");
  if (!arrivals.available) { box.replaceChildren(el("p", "meta", t("arrivals.unavailable"))); return; }
  const cols = ["N", "S"].map((dir) => {
    const col = el("section", "lp-dep-col");
    col.append(el("h3", null, t("lp.toward", { place: dir === "N" ? data.line.north : data.line.south })));
    const mine = (arrivals.arrivals[dir] || []).filter((a) => a.route === ROUTE || (ROUTE === "6" && a.route === "6X") || (ROUTE === "7" && a.route === "7X")).slice(0, 4);
    if (!mine.length) col.append(el("p", "meta", t("lp.noneSoon")));
    const ul = el("ul", "lp-dep-list");
    mine.forEach((a) => {
      const li = el("li");
      const mins = Math.max(0, Math.round((a.at * 1000 - Date.now()) / 60000));
      const c = el("strong", `countdown${mins <= 1 ? " soon" : ""}`, mins === 0 ? t("arrivals.now") : t("trip.min", { min: mins }));
      c.dataset.at = a.at;
      li.append(el("span", null, a.toward), c);
      ul.append(li);
    });
    col.append(ul);
    return col;
  });
  const when = arrivals.updated ? el("p", "meta", t("lx.updated", { time: fmtTime(new Date(arrivals.updated * 1000)) })) : "";
  box.replaceChildren(el("div", "lp-dep-cols"), when);
  box.firstChild.append(...cols);
}

function tick() {
  document.querySelectorAll("#lp-departures .countdown").forEach((n) => {
    const mins = Math.max(0, Math.round((Number(n.dataset.at) * 1000 - Date.now()) / 60000));
    n.textContent = mins === 0 ? t("arrivals.now") : t("trip.min", { min: mins });
    n.classList.toggle("soon", mins <= 1);
  });
}

// ---------- reliability ----------

async function loadReliability() {
  const box = $("lp-reliability");
  document.querySelectorAll("#lp-period button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.days) === relDays)));
  let rel;
  try { rel = await getJSON(`/api/reliability/?days=${relDays}&route=${ROUTE}`, { retries: 0 }); } catch (_) {
    box.replaceChildren(el("p", "meta", t("lx.an.failed")));
    return;
  }
  const line = rel.lines[ROUTE];
  if (!rel.enough || !line) {
    const since = rel.collecting_since ? new Date(rel.collecting_since).toLocaleString(locale(), { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : null;
    box.replaceChildren(el("p", "meta", since ? t("lx.an.collecting", { n: rel.snapshots, since, need: 12 }) : t("lx.an.none")));
    return;
  }
  const facts = el("div", "lx-tiles");
  const tile = (v, l) => { const d = el("div", "lx-tile"); d.append(el("strong", null, v), el("span", null, l)); return d; };
  facts.append(
    tile(pct(line.problem_share), t("lp.relShare")),
    tile(String(line.disruptions), t("lx.an.disruptions")),
    tile(line.disruption_minutes_avg === null ? "–" : t("lx.an.minutes", { n: line.disruption_minutes_avg }), t("lx.an.avgDuration")),
    tile(line.observed_wait_min === null ? "–" : t("lx.an.minutes", { n: line.observed_wait_min }), t("lx.an.avgWait")),
  );
  const hourly = relDays <= 2;
  const labels = rel.series.map((p) => {
    const d = new Date(p.t);
    return hourly ? d.toLocaleTimeString(locale(), { hour: "numeric" }) : d.toLocaleDateString(locale(), { month: "short", day: "numeric" });
  });
  const chart = lineChart({
    labels,
    series: [
      { name: longName(ROUTE), color: LINE_COLORS[ROUTE], values: rel.series.map((p) => p.line) },
      { name: t("lx.an.networkSeries"), color: "var(--muted)", values: rel.series.map((p) => p.network), dashed: true },
    ],
    format: (v) => pct(v), caption: t("lp.relCaption", { line: longName(ROUTE) }),
  });
  const eps = el("details", "lp-episodes");
  eps.append(el("summary", null, tn("lp.episodes", rel.episodes.length)));
  const ul = el("ul");
  rel.episodes.slice(0, 15).forEach((e) => ul.append(el("li", null, `${range(e.start, e.end, locale())} · ${t("lx.an.minutes", { n: e.minutes })} · ${statusLabel(e.status)}`)));
  eps.append(ul);
  box.replaceChildren(facts, chart, rel.episodes.length ? eps : "", el("p", "meta", t("lp.relMethod")));
}

// ---------- loading ----------

async function load() {
  try {
    data = await getJSON(`/api/lines/${encodeURIComponent(ROUTE)}/`);
  } catch (err) {
    if (!data) $("lp-now").replaceChildren(el("p", "bad", t("lx.loadFailed")));
    return;
  }
  renderHero();
  renderNow();
  renderDirections();
  renderPatterns();
  renderRoute();
  renderAccess();
  fillStations();
  markReady();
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
$("lp-station").addEventListener("change", () => {
  try { localStorage.setItem(STATION_KEY, $("lp-station").value); } catch (_) {}
  loadDepartures();
});
document.querySelectorAll("#lp-daytype button").forEach((b) => b.addEventListener("click", () => { dayType = b.dataset.day; renderPatterns(); renderDirections(); }));
document.querySelectorAll("#lp-period button").forEach((b) => b.addEventListener("click", () => { relDays = Number(b.dataset.days); loadReliability(); }));
onFavoritesChange(renderHero);

initShell({
  onLanguage: () => { renderHero(); if (data) { renderNow(); renderDirections(); renderPatterns(); renderRoute(); renderAccess(); renderDepartures(); } loadReliability(); },
  onUser: (user) => { signedIn = Boolean(user); loadFavorites(signedIn).catch(() => {}); renderHero(); },
});
renderHero();
load().then(loadDepartures);
loadReliability();
setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);
setInterval(() => { if (!document.hidden) loadDepartures(); }, DEPARTURES_MS);
setInterval(tick, TICK_MS);
