// /lines/: the live network dashboard. Every line as a card in its MTA colour, filters by
// what's going on, the problems right now, and reliability history with charts.
//   /api/status/       one status per line
//   /api/alerts/       alerts (the active ones fill "What's wrong right now" and the cards)
//   /api/elevators/    elevator outages per line
//   /api/reliability/  our own history of the MTA status feed

import { LINE_COLORS, LINE_ORDER, bullet, el, icon, longName, routeText } from "./components.js";
import { favoriteRoutes, isFavorite, loadFavorites, onFavoritesChange, toggleFavorite } from "./favorites.js";
import { duration, locale, t, tn } from "./i18n.js";
import { getJSON, initShell, markReady, toast } from "./shell.js";
import { barChart, lineChart, ring } from "./charts.js";
import { TRUNKS, category, relTime, severityClass, statusLabel } from "./lines-common.js";

const REFRESH_MS = 60 * 1000;
const FILTER_KEY = "nyc-transit-lines-filter";
const MAX_CARD_ALERT_CHARS = 140;
const $ = (id) => document.getElementById(id);

let statuses = {};
let alerts = [];
let outages = [];
let updatedAt = null;
let filter = "all";
let signedIn = false;
let analyticsDays = 7;
let analytics = null;

try { filter = localStorage.getItem(FILTER_KEY) || "all"; } catch (_) {}

// Old links (and push alerts) point at /lines/?route=A: that line now has its own page.
const asked = new URLSearchParams(window.location.search || "").get("route");
if (asked && LINE_ORDER.includes(asked.toUpperCase())) window.location.replace?.(`/lines/${asked.toUpperCase()}/`);

const pct = (v) => new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: v < 0.1 ? 1 : 0 }).format(v);
const statusOf = (route) => statuses[route] || { status: "Good Service", alerts: 0, upcoming: 0 };
const catOf = (route) => category(statusOf(route).status);

function matches(route) {
  const cat = catOf(route);
  const s = statusOf(route);
  switch (filter) {
    case "good": return cat === "good" || cat === "info";
    case "delays": return cat === "delays";
    case "suspended": return cat === "suspended";
    case "planned": return cat === "planned" || s.upcoming > 0;
    case "mine": return isFavorite(route);
    default: return true;
  }
}

function counts() {
  const routes = LINE_ORDER.filter((r) => statuses[r]);
  return {
    all: routes.length,
    good: routes.filter((r) => ["good", "info"].includes(catOf(r))).length,
    delays: routes.filter((r) => catOf(r) === "delays").length,
    suspended: routes.filter((r) => catOf(r) === "suspended").length,
    planned: routes.filter((r) => catOf(r) === "planned" || statusOf(r).upcoming > 0).length,
    mine: favoriteRoutes().length,
  };
}

function renderHero() {
  const c = counts();
  const bad = LINE_ORDER.filter((r) => ["delays", "suspended"].includes(catOf(r)));
  const head = $("lx-headline");
  head.replaceChildren();
  if (!bad.length) head.append(document.createTextNode(t("lx.allGood")));
  else {
    head.append(document.createTextNode(`${t("lx.troubleOn")} `));
    bad.forEach((r) => head.append(bullet(r, "small")));
  }
  const share = c.all ? c.good / c.all : 0;
  const box = el("div", "lx-health-ring");
  const color = share > 0.85 ? "var(--good)" : share > 0.6 ? "var(--planned-mark)" : "var(--bad)";
  box.append(ring(share, { size: 96, color, label: t("lx.healthLabel", { n: c.good, total: c.all }) }));
  const num = el("div", "lx-health-num");
  num.append(el("strong", null, `${c.good}/${c.all}`), el("span", null, t("lx.runningNormally")));
  box.append(num);
  const stats = el("ul", "lx-health-stats");
  const elev = outages.filter((o) => !o.upcoming && o.type === "Elevator").length;
  [["bad", c.delays + c.suspended, "lx.stat.problems"], ["planned", c.planned, "lx.stat.planned"], ["muted", elev, "lx.stat.elevators"]]
    .forEach(([cls, n, key]) => {
      const li = el("li", cls);
      li.append(el("b", null, String(n)), el("span", null, t(key)));
      stats.append(li);
    });
  $("lx-health").replaceChildren(box, stats);
  for (const [k, v] of Object.entries(c)) { const n = $(`lx-n-${k}`); if (n) n.textContent = String(v); }
  $("lx-mine-chip").hidden = !signedIn;
  if (updatedAt) $("lx-updated").textContent = `· ${t("lx.updated", { time: updatedAt.toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" }) })}`;
}

function lineAlerts(route) {
  return alerts.filter((a) => a.active && a.routes.includes(route) && a.type !== "Station Notice");
}

function card(route) {
  const s = statusOf(route);
  const cat = catOf(route);
  const a = document.createElement("a");
  a.className = `lx-card ${severityClass(cat)}`;
  a.href = `/lines/${encodeURIComponent(route)}/`;
  a.style.setProperty("--line", LINE_COLORS[route] || "#808183");
  const top = el("div", "lx-card-top");
  top.append(bullet(route, "big"));
  const names = el("div", "lx-card-names");
  names.append(el("strong", null, longName(route)));
  const pill = el("span", `lx-pill ${severityClass(cat)}`, statusLabel(s.status));
  names.append(pill);
  top.append(names);
  const star = el("button", `lx-star${isFavorite(route) ? " on" : ""}`);
  star.type = "button";
  star.setAttribute("aria-pressed", String(isFavorite(route)));
  star.setAttribute("aria-label", t(isFavorite(route) ? "lx.unsave" : "lx.save", { line: longName(route) }));
  star.append(icon("star"));
  star.addEventListener("click", async (event) => {
    event.preventDefault();
    event.stopPropagation();
    if (!signedIn) { toast(t("lx.signInToSave")); return; }
    try { await toggleFavorite(route); } catch (err) { toast(err.message); }
  });
  top.append(star);
  a.append(top);
  const first = lineAlerts(route)[0];
  if (first) {
    const p = el("p", "lx-card-alert");
    const text = first.header.length > MAX_CARD_ALERT_CHARS ? `${first.header.slice(0, MAX_CARD_ALERT_CHARS)}…` : first.header;
    p.append(routeText(text));
    a.append(p);
  }
  const meta = el("div", "lx-card-meta");
  const elev = outages.filter((o) => !o.upcoming && o.type === "Elevator" && o.lines.includes(route)).length;
  if (s.alerts) meta.append(tag(cat === "planned" ? "calendar" : "triangle-alert", tn(cat === "planned" ? "lx.plannedNow" : "lx.alertsNow", s.alerts), cat === "planned" ? "planned" : "bad"));
  if (s.upcoming) meta.append(tag("calendar", tn("lx.plannedSoon", s.upcoming), "planned"));
  if (elev) meta.append(tag("accessibility", tn("lx.elevatorsOut", elev), "muted"));
  if (meta.childNodes.length) a.append(meta);
  return a;
}

function tag(name, text, cls) {
  const span = el("span", `lx-tag ${cls}`);
  span.append(icon(name), document.createTextNode(text));
  return span;
}

function renderGrid() {
  const grid = $("lx-grid");
  const groups = [];
  TRUNKS.forEach((g) => {
    const routes = g.lines.filter((r) => statuses[r] && matches(r));
    if (!routes.length) return;
    const section = el("section", "lx-trunk");
    section.append(el("h3", "lx-trunk-name", t(g.name)));
    const row = el("div", "lx-trunk-cards");
    routes.forEach((r) => row.append(card(r)));
    section.append(row);
    groups.push(section);
  });
  grid.replaceChildren(...groups);
  $("lx-empty").hidden = groups.length > 0;
  document.querySelectorAll(".lx-filters .chip").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.filter === filter)));
}

function renderNow() {
  const active = alerts.filter((a) => a.active && ["delays", "suspended"].includes(category(a.type || "Service Change")));
  const seen = new Map();
  active.forEach((a) => {
    const g = seen.get(a.header) || { ...a, routes: [] };
    a.routes.forEach((r) => { if (!g.routes.includes(r) && LINE_ORDER.includes(r)) g.routes.push(r); });
    seen.set(a.header, g);
  });
  const list = $("lx-now-list");
  list.replaceChildren(...[...seen.values()].map((a) => {
    const li = el("li", `lx-now-item ${severityClass(category(a.type))}`);
    const lines = el("div", "lx-now-lines");
    a.routes.forEach((r) => {
      const link = document.createElement("a");
      link.href = `/lines/${r}/`;
      link.append(bullet(r, "small"));
      lines.append(link);
    });
    const body = el("div");
    body.append(el("strong", "lx-now-type", statusLabel(a.type || "Service Change")));
    const p = el("p");
    p.append(routeText(a.header));
    body.append(p);
    if (a.start) body.append(el("span", "meta", t("lx.since", { when: relTime(a.start, locale()) })));
    li.append(lines, body);
    return li;
  }));
  $("lx-now").hidden = seen.size === 0;
}

function render() {
  renderHero();
  renderGrid();
  renderNow();
  markReady();
}

async function load() {
  const [s, a, e] = await Promise.allSettled([
    getJSON("/api/status/"), getJSON("/api/alerts/?active=1"), getJSON("/api/elevators/", { retries: 0 }),
  ]);
  if (s.status === "fulfilled") { statuses = s.value.routes || {}; updatedAt = new Date(); }
  else if (!Object.keys(statuses).length) {
    $("lx-grid").replaceChildren(el("p", "bad", t("lx.loadFailed")));
    return;
  }
  if (a.status === "fulfilled") alerts = a.value.alerts || [];
  if (e.status === "fulfilled") outages = e.value.outages || [];
  render();
}

// ---------- analytics ----------

function dayLabel(iso, hourly) {
  const d = new Date(iso);
  return hourly ? d.toLocaleTimeString(locale(), { hour: "numeric" }) : d.toLocaleDateString(locale(), { month: "short", day: "numeric" });
}

function collecting(data) {
  const box = el("div", "lx-collecting");
  box.append(icon("activity"));
  const since = data.collecting_since ? new Date(data.collecting_since).toLocaleString(locale(), { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : null;
  const text = el("div");
  text.append(el("strong", null, t("lx.an.collectingTitle")));
  text.append(el("p", "meta", since ? t("lx.an.collecting", { n: data.snapshots, since, need: 12 }) : t("lx.an.none")));
  box.append(text);
  return box;
}

function renderAnalytics() {
  const body = $("lx-an-body");
  const data = analytics;
  if (!data) return;
  document.querySelectorAll(".lx-analytics .seg button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.days) === analyticsDays)));
  if (!data.enough) { body.replaceChildren(collecting(data)); return; }
  const tiles = el("div", "lx-tiles");
  const lines = Object.entries(data.lines).filter(([r]) => LINE_ORDER.includes(r));
  const waits = lines.map(([, v]) => v.observed_wait_min).filter((v) => v !== null);
  const durs = lines.map(([, v]) => v.disruption_minutes_avg).filter((v) => v !== null);
  const tile = (value, label, note) => {
    const d = el("div", "lx-tile");
    d.append(el("strong", null, value), el("span", null, label));
    if (note) d.append(el("small", "meta", note));
    return d;
  };
  tiles.append(
    tile(pct(data.network?.problem_share ?? 0), t("lx.an.networkShare"), t("lx.an.networkShareNote")),
    tile(String(data.network?.disruptions ?? 0), t("lx.an.disruptions"), t("lx.an.disruptionsNote")),
    tile(durs.length ? duration(durs.reduce((a, b) => a + b, 0) / durs.length) : "–", t("lx.an.avgDuration"), durs.length ? "" : t("lx.an.noDisruptions")),
    tile(waits.length ? t("lx.an.minutes", { n: (waits.reduce((a, b) => a + b, 0) / waits.length).toFixed(1) }) : "–", t("lx.an.avgWait"), waits.length ? t("lx.an.waitNote") : t("lx.an.waitCollecting")),
  );
  const hourly = data.series.length && analyticsDays <= 2;
  const chart = lineChart({
    labels: data.series.map((p) => dayLabel(p.t, hourly)),
    series: [{ name: t("lx.an.networkSeries"), color: "var(--bad)", values: data.series.map((p) => p.network) }],
    format: (v) => pct(v), caption: t("lx.an.chartCaption"),
  });
  const compareHead = el("div", "lx-compare-head");
  compareHead.append(el("h3", null, t("lx.an.compare")));
  const sort = el("select", "field lx-sort");
  sort.setAttribute("aria-label", t("lx.an.compare")); // the visible heading isn't tied to the control
  [["problem", "lx.an.sortProblems"], ["duration", "lx.an.sortDuration"], ["wait", "lx.an.sortWait"]].forEach(([v, k]) => {
    const o = el("option", null, t(k)); o.value = v; sort.append(o);
  });
  sort.value = renderAnalytics.sort || "problem";
  sort.addEventListener("change", () => { renderAnalytics.sort = sort.value; renderAnalytics(); });
  compareHead.append(sort);
  const metric = { problem: (v) => v.problem_share, duration: (v) => v.disruption_minutes_avg, wait: (v) => v.observed_wait_min }[sort.value];
  const fmt = { problem: pct, duration: (v) => duration(v), wait: (v) => t("lx.an.minutes", { n: v }) }[sort.value];
  const rows = lines
    .map(([r, v]) => ({ r, v: metric(v) }))
    .sort((a, b) => (b.v ?? -1) - (a.v ?? -1) || LINE_ORDER.indexOf(a.r) - LINE_ORDER.indexOf(b.r))
    .map(({ r, v }) => {
      const label = document.createElement("a");
      label.href = `/lines/${r}/`;
      label.append(bullet(r, "small"));
      return { label, value: v ?? null, color: LINE_COLORS[r] };
    });
  const since = data.collecting_since ? new Date(data.collecting_since).toLocaleDateString(locale(), { month: "short", day: "numeric" }) : "";
  body.replaceChildren(tiles, chart, compareHead, barChart({ rows, format: fmt, caption: t("lx.an.compare") }),
    el("p", "meta lx-method", t("lx.an.method", { n: data.snapshots, since, hours: data.covered_hours })));
}

async function loadAnalytics() {
  try {
    analytics = await getJSON(`/api/reliability/?days=${analyticsDays}`, { retries: 0 });
    renderAnalytics();
  } catch (_) {
    $("lx-an-body").replaceChildren(el("p", "meta", t("lx.an.failed")));
  }
}

// ---------- wiring ----------

document.querySelectorAll(".lx-filters .chip").forEach((b) => b.addEventListener("click", () => {
  filter = b.dataset.filter;
  try { localStorage.setItem(FILTER_KEY, filter); } catch (_) {}
  renderGrid();
}));
document.querySelectorAll(".lx-analytics .seg button").forEach((b) => b.addEventListener("click", () => {
  analyticsDays = Number(b.dataset.days);
  loadAnalytics();
}));
$("lx-refresh").addEventListener("click", load);
onFavoritesChange(() => { if (Object.keys(statuses).length) { renderHero(); renderGrid(); } });

initShell({
  onLanguage: () => { if (Object.keys(statuses).length) render(); renderAnalytics(); },
  onUser: (user) => {
    signedIn = Boolean(user);
    if (!signedIn && filter === "mine") filter = "all";
    loadFavorites(signedIn).catch(() => {});
    if (Object.keys(statuses).length) renderHero();
  },
});
load();
loadAnalytics();
setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);
