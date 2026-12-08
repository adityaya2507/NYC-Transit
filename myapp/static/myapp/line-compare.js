// /lines/compare/?lines=A,J,F: subway lines side by side.
//   GET /api/lines/compare/?routes=...&days=30
// Official MTA figures (last 12 months) and this site's own observations are labelled apart;
// a metric without enough data shows "–", never a made-up number.

import "./i18n-line.js";
import { LINE_COLORS, LINE_ORDER, bullet, el, longName } from "./components.js";
import { locale, t, tn } from "./i18n.js";
import { getJSON, initShell, markReady } from "./shell.js";
import { groupedBars } from "./charts.js";
import { extremes } from "./line-compare-core.js";

const MAX_LINES = 6;
const DEFAULT_LINES = ["J", "A", "F", "7"];
const $ = (id) => document.getElementById(id);

const pct = (v) => new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: 0 }).format(v);
const num = (v) => new Intl.NumberFormat(locale(), { maximumFractionDigits: 1 }).format(v);

// [key, title, value(line data), format, higher is better, source]
export const METRICS = [
  ["cjtp", "cmp.m.cjtp", (d) => d.official?.cjtp ?? null, pct, true, "official"],
  ["apt", "cmp.m.apt", (d) => d.official?.apt ?? null, (v) => t("la.minShort", { n: num(v) }), false, "official"],
  ["wa", "cmp.m.wa", (d) => d.official?.wa ?? null, pct, true, "official"],
  ["problem", "cmp.m.problem", (d) => d.observed?.problem_share ?? null, pct, false, "observed"],
  ["wait", "cmp.m.wait", (d) => d.observed?.observed_wait_min ?? null, (v) => t("la.minShort", { n: num(v) }), false, "observed"],
  ["late", "cmp.m.late", (d) => d.observed?.late_share ?? null, pct, false, "observed"],
  ["tph", "cmp.m.tph", (d) => d.scheduled_per_hour ?? null, (v) => t("lp.perHour", { n: num(v) }), true, "timetable"],
  ["access", "cmp.m.access", (d) => (d.stations ? d.step_free / d.stations : null), pct, true, "stations"],
  ["planned", "cmp.m.planned", (d) => d.planned_14d ?? null, (v) => String(v), false, "planned"],
];

let selected = [];
let days = 30;
let data = null;

function readUrl() {
  const p = new URLSearchParams(location.search);
  const lines = (p.get("lines") || "").toUpperCase().split(",").filter((r) => LINE_ORDER.includes(r));
  selected = [...new Set(lines)].slice(0, MAX_LINES);
  if (selected.length < 2) selected = [...new Set([...selected, ...DEFAULT_LINES])].slice(0, Math.max(2, Math.min(MAX_LINES, selected.length + 3)));
}

function writeUrl() {
  const url = new URL(location.href);
  url.searchParams.set("lines", selected.join(","));
  history.replaceState(null, "", url);
}

function picker() {
  $("cmp-picker").replaceChildren(...LINE_ORDER.map((r) => {
    const b = el("button", "cmp-pick");
    b.type = "button";
    b.append(bullet(r, "small"));
    b.setAttribute("aria-pressed", String(selected.includes(r)));
    b.setAttribute("aria-label", longName(r));
    b.title = longName(r);
    b.addEventListener("click", () => {
      if (selected.includes(r)) { if (selected.length > 1) selected = selected.filter((x) => x !== r); }
      else if (selected.length < MAX_LINES) selected = [...selected, r];
      else selected = [...selected.slice(1), r];
      writeUrl();
      picker();
      draw();
    });
    return b;
  }));
}

function metricCard([key, title, value, format, higher, source]) {
  const c = el("section", "la-card");
  c.append(el("h3", null, t(title)));
  c.append(el("p", "la-note", `${t(`cmp.src.${source}`)} · ${t(higher ? "cmp.higher" : "cmp.lower")}`));
  const vals = selected.map((r) => [r, data.lines[r] ? value(data.lines[r]) : null]);
  const max = key === "cjtp" || key === "wa" || key === "access" || key === "late" ? 1 : null;
  c.append(groupedBars({
    groups: [{ label: "", bars: vals.map(([r, v]) => ({ name: longName(r), value: v, color: LINE_COLORS[r] })) }],
    format, caption: t(title), max,
  }));
  c.dataset.metric = key;
  return c;
}

function table() {
  const wrap = el("div", "card lp-section cmp-table-wrap");
  const tbl = el("table", "cmp-table");
  const head = el("tr");
  head.append(el("th", null, t("cmp.line")), ...METRICS.map(([, title]) => el("th", null, t(title))));
  const thead = el("thead");
  thead.append(head);
  tbl.append(thead);
  const ext = METRICS.map(([, , value, , higher]) => extremes(selected.map((r) => [r, data.lines[r] ? value(data.lines[r]) : null]), higher));
  const body = el("tbody");
  selected.forEach((r) => {
    const tr = el("tr");
    const th = el("td");
    const a = document.createElement("a");
    a.className = "cmp-line";
    a.href = `/lines/${encodeURIComponent(r)}/`;
    a.append(bullet(r, "small"), document.createTextNode(longName(r)));
    th.append(a);
    tr.append(th);
    METRICS.forEach(([, , value, format], i) => {
      const v = data.lines[r] ? value(data.lines[r]) : null;
      const td = el("td", ext[i].best === r ? "best" : ext[i].worst === r ? "worst" : "", v === null ? "–" : format(v));
      tr.append(td);
    });
    body.append(tr);
  });
  tbl.append(body);
  wrap.append(el("h2", null, t("cmp.table")), tbl);
  return wrap;
}

async function load() {
  document.querySelectorAll("#cmp-period button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.days) === days)));
  try {
    data = await getJSON(`/api/lines/compare/?days=${days}`, { timeout: 30000 });
  } catch (_) {
    $("cmp-mount").replaceChildren(el("p", "bad", t("lx.loadFailed")));
    return;
  }
  draw();
  markReady();
}

function draw() {
  if (!data) return;
  const notes = [];
  if (!data.enough) notes.push(el("p", "meta", t("cmp.collecting", { n: data.snapshots, need: data.min_snapshots })));
  if (selected.some((r) => r === "J" || r === "Z")) notes.push(el("p", "meta", t("cmp.jz")));
  const grid = el("div", "cmp-grid");
  grid.append(...METRICS.map(metricCard));
  const now = el("p", "meta", t("cmp.now", { day: t(`lp.${data.now.day_type}`), band: t(`band.${data.now.band}`) }));
  const src = el("p", "meta");
  src.append(document.createTextNode(t("cmp.sources")));
  $("cmp-mount").replaceChildren(...notes, grid, table(), now, src);
  $("cmp-summary").textContent = tn("cmp.summary", selected.length, { lines: selected.map(longName).join(", ") });
}

document.querySelectorAll("#cmp-period button").forEach((b) => b.addEventListener("click", () => { days = Number(b.dataset.days); load(); }));
initShell({ onLanguage: () => { picker(); draw(); } });
readUrl();
writeUrl();
picker();
load();
