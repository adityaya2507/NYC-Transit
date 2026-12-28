// The analytics dashboard on a line page. Two kinds of data, always labelled:
//   - our own observations (status snapshots every 5-10 min, live-feed gaps and delays vs the
//     timetable): /api/lines/<route>/analytics/?days=
//   - the MTA's official monthly figures from data.ny.gov (included in the same answer)
// plus how the line compares with every other line: /api/lines/compare/
// Nothing is shown as a number unless enough observations stand behind it.

import { LINE_COLORS, bullet, el, longName } from "./components.js";
import { duration, locale, t, tn } from "./i18n.js";
import { getJSON } from "./shell.js";
import { barChart, groupedBars, heatmap, lineChart, timeline } from "./charts.js";
import { statusLabel } from "./lines-common.js";
import { nyClockText, nyDate, nyDateText, nyDateTimeText } from "./ny-time.js";

export const PERIODS = [1, 7, 30, 90];
const SEGMENTS = ["peak", "offpeak", "weekend"];
const NETWORK_COLOR = "var(--muted)";
// Chart width (viewBox units) in full-width cards, so text keeps its size on wide screens.
const wide = () => (window.innerWidth > 980 ? 1100 : 640);

const pct = (v, digits) => new Intl.NumberFormat(locale(), { style: "percent", maximumFractionDigits: digits ?? (v < 0.1 ? 1 : 0) }).format(v);
const num = (v, d = 1) => new Intl.NumberFormat(locale(), { maximumFractionDigits: d }).format(v);
const monthLabel = (m) => {
  const [y, mo] = m.split("-").map(Number);
  return nyDateText(nyDate(y, mo, 15, 12), locale(), { month: "short", year: "numeric" });
};

function tile(value, label, note = "", cls = "") {
  const d = el("div", `la-tile ${cls}`);
  d.append(el("strong", null, value), el("span", null, label));
  if (note) d.append(el("small", null, note));
  return d;
}

function card(title, ...children) {
  const c = el("section", "la-card");
  c.append(el("h3", null, title), ...children);
  return c;
}

/** Mean of the values for a period / day type in official rows, by month. */
function officialSeries(rows, months, pick, filter) {
  return months.map((m) => {
    const hit = rows.filter((r) => r.month === m && filter(r));
    const vals = hit.map(pick).filter((v) => v !== null && v !== undefined);
    return vals.length ? vals.reduce((a, b) => a + b, 0) / vals.length : null;
  });
}

export function renderOfficial(route, off) {
  const color = LINE_COLORS[route] || "#808183";
  if (!off || !off.available) {
    const msg = off?.loading ? t("la.officialLoading") : off?.error ? t("la.officialError") : route === "SI" ? t("la.officialNoSI") : t("la.officialLoading");
    return card(t("la.official"), el("p", "meta", msg));
  }
  const months = off.months.slice(-24);
  const labels = months.map(monthLabel);
  const parts = [];
  const shared = off.shared_with.length ? t("la.officialShared", { lines: [route, ...off.shared_with].join("/") }) : "";
  parts.push(el("p", "meta", [t("la.officialIntro"), shared].filter(Boolean).join(" ")));
  const net = off.network;
  if (off.journey.length) {
    parts.push(lineChart({
      labels,
      series: [
        { name: t("la.peak"), color, values: officialSeries(off.journey, months, (r) => r.cjtp, (r) => r.period === "peak") },
        { name: t("la.offpeak"), color: `color-mix(in srgb, ${color} 45%, var(--muted))`, values: officialSeries(off.journey, months, (r) => r.cjtp, (r) => r.period === "offpeak") },
        { name: t("la.networkPeak"), color: NETWORK_COLOR, dashed: true, values: officialSeries(net.journey, months, (r) => r.cjtp, (r) => r.period === "peak") },
      ],
      format: (v) => pct(v), caption: t("la.cjtpCaption", { line: longName(route) }), height: 220, width: wide(), min: "auto",
    }));
    parts.push(el("p", "la-note", t("la.cjtpNote")));
    parts.push(lineChart({
      labels,
      series: [
        { name: t("la.peak"), color, values: officialSeries(off.journey, months, (r) => r.apt, (r) => r.period === "peak") },
        { name: t("la.offpeak"), color: `color-mix(in srgb, ${color} 45%, var(--muted))`, values: officialSeries(off.journey, months, (r) => r.apt, (r) => r.period === "offpeak") },
        { name: t("la.networkPeak"), color: NETWORK_COLOR, dashed: true, values: officialSeries(net.journey, months, (r) => r.apt, (r) => r.period === "peak") },
      ],
      format: (v) => t("la.minShort", { n: num(v) }), caption: t("la.aptCaption", { line: longName(route) }), height: 190, width: wide(),
    }));
    parts.push(el("p", "la-note", t("la.aptNote")));
  }
  if (off.wait.length) {
    parts.push(lineChart({
      labels,
      series: [
        { name: t("la.weekdayPeak"), color, values: officialSeries(off.wait, months, (r) => r.wa, (r) => r.day_type === "weekday" && r.period === "peak") },
        { name: t("la.weekdayOffpeak"), color: `color-mix(in srgb, ${color} 45%, var(--muted))`, values: officialSeries(off.wait, months, (r) => r.wa, (r) => r.day_type === "weekday" && r.period === "offpeak") },
        { name: t("la.weekend"), color: "var(--estimate)", values: officialSeries(off.wait, months, (r) => r.wa, (r) => r.day_type === "weekend") },
      ],
      format: (v) => pct(v), caption: t("la.waCaption", { line: longName(route) }), height: 190, width: wide(), min: "auto",
    }));
    parts.push(el("p", "la-note", t("la.waNote")));
  }
  const src = el("p", "meta la-src");
  src.append(document.createTextNode(`${t("la.source")} `));
  [["journey", "la.srcJourney"], ["wait", "la.srcWait"]].forEach(([k, label], i) => {
    const a = document.createElement("a");
    a.href = off.sources[k];
    a.target = "_blank";
    a.rel = "noopener";
    a.textContent = t(label);
    if (i) src.append(document.createTextNode(" · "));
    src.append(a);
  });
  parts.push(src);
  const c = card(t("la.official"), ...parts);
  c.classList.add("wide");
  return c;
}

function segmentBlock(detail) {
  const s = detail.segments;
  const name = { peak: t("la.seg.peak"), offpeak: t("la.seg.offpeak"), weekend: t("la.seg.weekend") };
  const groups = [];
  if (SEGMENTS.some((k) => s[k].problem_share !== null)) {
    groups.push({ label: t("la.problemShare"), bars: SEGMENTS.map((k) => ({ name: name[k], value: s[k].problem_share, color: "var(--bad)", note: tn("la.checks", s[k].n) })) });
  }
  const parts = [];
  if (groups.length) parts.push(groupedBars({ groups, format: (v) => pct(v), caption: t("la.segCaption"), max: Math.max(0.05, ...SEGMENTS.map((k) => s[k].problem_share || 0)) }));
  if (SEGMENTS.some((k) => s[k].wait_min !== null)) {
    parts.push(groupedBars({ groups: [{ label: t("lx.an.avgWait"), bars: SEGMENTS.map((k) => ({ name: name[k], value: s[k].wait_min, color: "var(--accent)" })) }], format: (v) => t("la.minShort", { n: num(v) }), caption: t("lx.an.avgWait") }));
  }
  if (SEGMENTS.some((k) => s[k].late_share !== null)) {
    parts.push(groupedBars({ groups: [{ label: t("la.lateShare"), bars: SEGMENTS.map((k) => ({ name: name[k], value: s[k].late_share, color: "var(--planned-mark)" })) }], format: (v) => pct(v), caption: t("la.lateShare"), max: 1 }));
  }
  if (!parts.length) parts.push(el("p", "meta", t("la.segCollecting", { need: 12 })));
  parts.push(el("p", "la-note", t("la.segNote")));
  return card(t("la.segments"), ...parts);
}

function heatBlock(detail) {
  const days = Array.from({ length: 7 }, (_, i) => nyDateText(nyDate(2024, 1, 1 + i, 12), locale(), { weekday: "short" }));
  const hour = (h) => nyClockText(nyDate(2024, 1, 1, h), locale(), { hour: "numeric" });
  const any = detail.heatmap.some((c) => c.share !== null);
  const parts = [heatmap({
    cells: detail.heatmap, dayLabels: days, hourLabel: hour, format: (v) => pct(v), caption: t("la.heatCaption"),
    nLabel: (n) => tn("la.checks", n),
  })];
  parts.push(el("p", "la-note", any ? t("la.heatNote", { need: detail.min_cell }) : t("la.heatEmpty", { need: detail.min_cell })));
  return card(t("la.heat"), ...parts);
}

function timelineBlock(data) {
  const d = data.detail;
  const parts = [];
  if (!d.from) return card(t("la.timeline"), el("p", "meta", t("lx.an.none")));
  const from = new Date(Math.min(Date.parse(d.from), Date.now() - data.days * 86400000));
  const to = new Date();
  const ticks = [];
  const step = data.days <= 1 ? 6 * 3600000 : data.days <= 7 ? 86400000 : data.days <= 30 ? 5 * 86400000 : 15 * 86400000;
  for (let at = to.getTime(); at > from.getTime(); at -= step) {
    const dd = new Date(at);
    ticks.push([dd, data.days <= 1 ? nyClockText(dd, locale(), { hour: "numeric" }) : nyDateText(dd, locale(), { month: "short", day: "numeric" })]);
  }
  const items = d.timeline.map((e) => ({
    start: new Date(e.start), end: new Date(e.end), cls: /suspend/i.test(e.status) ? "severe" : "",
    label: `${statusLabel(e.status)} · ${nyDateTimeText(e.start, locale(), { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" })} · ${duration(e.minutes)}`,
  }));
  parts.push(timeline({ from, to, items, ticks: ticks.reverse(), caption: t("la.timelineCaption"), width: wide() }));
  const covered = el("p", "la-note", t("la.timelineNote", { since: nyDateTimeText(d.from, locale(), { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) }));
  parts.push(covered);
  if (data.episodes.length) {
    const list = el("details", "la-episodes");
    list.append(el("summary", null, tn("lp.episodes", data.episodes.length)));
    const ul = el("ul");
    data.episodes.slice(0, 20).forEach((e) => {
      const when = nyDateTimeText(e.start, locale(), { weekday: "short", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
      ul.append(el("li", null, `${when} · ${duration(e.minutes)} · ${statusLabel(e.status)}`));
    });
    list.append(ul);
    parts.push(list);
  } else parts.push(el("p", "meta", t("lx.an.noDisruptions")));
  const c = card(t("la.timeline"), ...parts);
  c.classList.add("wide");
  return c;
}

function trendBlock(route, data) {
  const hourly = data.days <= 2;
  const labels = data.series.map((p) => {
    const d = new Date(p.t);
    return hourly ? nyClockText(d, locale(), { hour: "numeric" }) : nyDateText(d, locale(), { month: "short", day: "numeric" });
  });
  const parts = [lineChart({
    labels,
    series: [
      { name: longName(route), color: LINE_COLORS[route], values: data.series.map((p) => p.line) },
      { name: t("lx.an.networkSeries"), color: NETWORK_COLOR, values: data.series.map((p) => p.network), dashed: true },
    ],
    format: (v) => pct(v), caption: t("lp.relCaption", { line: longName(route) }), height: 210, width: wide(),
  })];
  if (data.series.some((p) => p.wait !== null && p.wait !== undefined) || data.series.some((p) => p.delay !== null && p.delay !== undefined)) {
    parts.push(lineChart({
      labels,
      series: [
        { name: t("lx.an.avgWait"), color: "var(--accent)", values: data.series.map((p) => p.wait ?? null) },
        { name: t("la.medianDelay"), color: "var(--planned-mark)", values: data.series.map((p) => p.delay ?? null) },
      ],
      format: (v) => t("la.minShort", { n: num(v) }), caption: t("la.waitTrend"), height: 190, width: wide(),
    }));
  }
  const c = card(t("la.trend"), ...parts);
  c.classList.add("wide");
  return c;
}

export function compareBlock(route, cmp) {
  const parts = [];
  const lines = Object.entries(cmp.lines);
  const off = lines.filter(([, v]) => v.official?.cjtp != null).sort((a, b) => b[1].official.cjtp - a[1].official.cjtp);
  if (off.length) {
    const rank = off.findIndex(([r]) => r === route);
    if (rank >= 0) parts.push(el("p", "la-rank", t("la.rank", { line: longName(route), n: rank + 1, total: off.length })));
    parts.push(barChart({
      rows: off.map(([r, v]) => {
        const label = el("span", `la-bar-label${r === route ? " me" : ""}`);
        label.append(bullet(r, "tiny"));
        return { label, value: v.official.cjtp, color: r === route ? LINE_COLORS[r] : "var(--rule-strong)" };
      }),
      format: (v) => pct(v), caption: t("la.cmpCaption"), max: 1,
    }));
    parts.push(el("p", "la-note", t("la.cmpNote")));
  } else parts.push(el("p", "meta", t("la.officialLoading")));
  const a = document.createElement("a");
  a.className = "btn";
  a.href = `/lines/compare/?lines=${encodeURIComponent(route)}`;
  a.textContent = t("la.openCompare");
  parts.push(a);
  return card(t("la.compare"), ...parts);
}

export function createAnalytics({ route, mount, periodGroup }) {
  let days = 30;
  let compare = null;

  async function load() {
    periodGroup.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(Number(b.dataset.days) === days)));
    mount.setAttribute("aria-busy", "true");
    let data;
    try {
      data = await getJSON(`/api/lines/${encodeURIComponent(route)}/analytics/?days=${days}`, { retries: 1, timeout: 30000 });
    } catch (_) {
      mount.replaceChildren(el("p", "meta", t("lx.an.failed")));
      mount.removeAttribute("aria-busy");
      return;
    }
    if (!compare) {
      try { compare = await getJSON("/api/lines/compare/?days=30", { retries: 0, timeout: 30000 }); } catch (_) { compare = null; }
    }
    draw(data);
    mount.removeAttribute("aria-busy");
  }

  function draw(data) {
    const line = data.line;
    const blocks = [];
    const since = data.collecting_since ? new Date(data.collecting_since).toLocaleString(locale(), { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : null;
    const tiles = el("div", "la-tiles");
    if (!data.enough || !line) {
      tiles.append(tile("–", t("lx.an.collectingTitle"), since ? t("lx.an.collecting", { n: data.snapshots, since, need: data.thresholds.snapshots }) : t("lx.an.none"), "wide"));
    } else {
      const net = data.network?.problem_share;
      tiles.append(
        tile(pct(line.problem_share), t("lp.relShare"), net != null ? t("la.vsNetwork", { v: pct(net) }) : ""),
        tile(String(line.disruptions), t("lx.an.disruptions"), line.disruption_minutes_avg != null ? t("la.avgLong", { d: duration(line.disruption_minutes_avg) }) : t("lx.an.noDisruptions")),
        tile(line.disruption_minutes_max != null ? duration(line.disruption_minutes_max) : "–", t("la.longest")),
        tile(line.observed_wait_min != null ? t("la.minShort", { n: num(line.observed_wait_min) }) : "–", t("lx.an.avgWait"),
          line.observed_wait_min != null ? t("lx.an.waitNote") : t("la.samples", { n: line.headway_samples, need: data.thresholds.waits })),
        tile(line.late_share != null ? pct(line.late_share) : "–", t("la.lateShare"),
          line.late_share != null ? t("la.medianLate", { n: num(line.delay_median_min) }) : t("la.lateCollecting")),
      );
    }
    blocks.push(tiles);
    const method = el("p", "la-note la-method", since ? t("lx.an.method", { n: data.snapshots, since, hours: data.covered_hours }) : "");
    blocks.push(method);
    const grid = el("div", "la-grid");
    grid.append(heatBlock(data.detail), segmentBlock(data.detail), timelineBlock(data));
    if (data.enough) grid.append(trendBlock(route, data));
    grid.append(renderOfficial(route, data.official));
    if (compare) grid.append(compareBlock(route, compare));
    blocks.push(grid);
    mount.replaceChildren(...blocks);
  }

  periodGroup.querySelectorAll("button").forEach((b) => b.addEventListener("click", () => { days = Number(b.dataset.days); load(); }));
  return { load };
}
