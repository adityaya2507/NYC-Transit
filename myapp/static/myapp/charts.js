// Small, dependency-free SVG charts for the Lines pages.
// Every chart also renders a visually hidden table with the same numbers (screen readers),
// draws gaps (not zeros) where there isn't enough data, and follows the page's colours.

import { el } from "./components.js";

const NS = "http://www.w3.org/2000/svg";
const PAD = { top: 12, right: 16, bottom: 26, left: 56 };
const TICKS = 4;

function svg(tag, attrs = {}) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  return node;
}

function hiddenTable(caption, head, rows) {
  const table = el("table", "visually-hidden");
  table.append(el("caption", null, caption));
  const thead = el("tr");
  head.forEach((h) => thead.append(el("th", null, h)));
  table.append(thead);
  rows.forEach((r) => {
    const tr = el("tr");
    r.forEach((c) => tr.append(el("td", null, c)));
    table.append(tr);
  });
  return table;
}

/**
 * Line chart. series: [{name, color, values: [number|null]}]; labels: x labels (same length).
 * format(v) formats a value for the axis and the tooltip.
 */
export function lineChart({ labels, series, format = (v) => String(v), caption = "", max = null, min = 0, height = 200, width = 640 }) {
  const box = el("figure", "chart");
  const all = series.flatMap((s) => s.values).filter((v) => v !== null && v !== undefined);
  const top = max ?? Math.max(0.0001, ...all) * 1.1;
  // min "auto": start the axis a little below the lowest value (for shares that never get near 0).
  const bottom = min === "auto" && all.length ? Math.max(0, Math.min(...all) - (top - Math.min(...all)) * 0.25) : (min === "auto" ? 0 : min);
  const x = (i) => PAD.left + (labels.length <= 1 ? 0 : (i / (labels.length - 1)) * (width - PAD.left - PAD.right));
  const y = (v) => PAD.top + (1 - (v - bottom) / (top - bottom || 1)) * (height - PAD.top - PAD.bottom);
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": caption, class: "chart-svg" });
  for (let i = 0; i <= TICKS; i += 1) {
    const v = bottom + ((top - bottom) * i) / TICKS;
    root.append(svg("line", { x1: PAD.left, x2: width - PAD.right, y1: y(v), y2: y(v), class: "chart-grid" }));
    const label = svg("text", { x: PAD.left - 6, y: y(v) + 4, class: "chart-axis", "text-anchor": "end" });
    label.textContent = format(v);
    root.append(label);
  }
  const every = Math.max(1, Math.ceil(labels.length / 7));
  labels.forEach((l, i) => {
    if (i % every && i !== labels.length - 1) return;
    const label = svg("text", { x: x(i), y: height - 6, class: "chart-axis", "text-anchor": "middle" });
    label.textContent = l;
    root.append(label);
  });
  series.forEach((s, si) => {
    let d = "";
    let area = "";
    let run = [];
    const flush = () => {
      if (run.length) {
        area += `M${x(run[0][0])},${y(bottom)} ` + run.map(([i, v]) => `L${x(i)},${y(v)}`).join(" ") + ` L${x(run[run.length - 1][0])},${y(bottom)} Z `;
      }
      run = [];
    };
    s.values.forEach((v, i) => {
      if (v === null || v === undefined) { flush(); return; }
      d += `${run.length ? "L" : "M"}${x(i)},${y(v)} `;
      run.push([i, v]);
    });
    flush();
    if (si === 0 && area) root.append(svg("path", { d: area, class: "chart-area", style: `--c:${s.color}` }));
    if (d) root.append(svg("path", { d, class: "chart-line", style: `--c:${s.color}`, "stroke-dasharray": s.dashed ? "5 4" : "" }));
    s.values.forEach((v, i) => {
      if (v === null || v === undefined) return;
      const dot = svg("circle", { cx: x(i), cy: y(v), r: 3, class: "chart-dot", style: `--c:${s.color}` });
      const tip = svg("title");
      tip.textContent = `${s.name} · ${labels[i]}: ${format(v)}`;
      dot.append(tip);
      root.append(dot);
    });
  });
  box.append(root);
  if (series.length > 1) {
    const legend = el("figcaption", "chart-legend");
    series.forEach((s) => {
      const item = el("span", "chart-key");
      const swatch = el("span", `chart-swatch${s.dashed ? " dashed" : ""}`);
      swatch.style.setProperty("--c", s.color);
      item.append(swatch, document.createTextNode(s.name));
      legend.append(item);
    });
    box.append(legend);
  }
  box.append(hiddenTable(caption, ["", ...series.map((s) => s.name)],
    labels.map((l, i) => [l, ...series.map((s) => (s.values[i] === null || s.values[i] === undefined ? "–" : format(s.values[i])))])));
  return box;
}

/** Horizontal bars: rows [{label (Node|string), value, color, note}]. */
export function barChart({ rows, format = (v) => String(v), caption = "", max = null }) {
  const top = max ?? Math.max(0.0001, ...rows.map((r) => r.value ?? 0));
  const list = el("ol", "bars");
  list.setAttribute("aria-label", caption);
  rows.forEach((r) => {
    const li = el("li", "bar-row");
    const label = el("span", "bar-label");
    label.append(r.label);
    const track = el("span", "bar-track");
    const fill = el("span", "bar-fill");
    fill.style.setProperty("--c", r.color || "var(--accent)");
    fill.style.setProperty("--w", `${r.value === null ? 0 : Math.max(1.5, (r.value / top) * 100)}%`);
    track.append(fill);
    li.append(label, track, el("span", "bar-value", r.value === null ? "–" : format(r.value)));
    if (r.note) li.title = r.note;
    list.append(li);
  });
  return list;
}

/** A ring showing a share (0..1). */
export function ring(share, { size = 76, color = "var(--good)", label = "" } = {}) {
  const r = (size - 10) / 2;
  const c = 2 * Math.PI * r;
  const root = svg("svg", { viewBox: `0 0 ${size} ${size}`, width: size, height: size, class: "ring", role: "img", "aria-label": label });
  root.append(svg("circle", { cx: size / 2, cy: size / 2, r, class: "ring-track" }));
  root.append(svg("circle", {
    cx: size / 2, cy: size / 2, r, class: "ring-fill", style: `--c:${color}`,
    "stroke-dasharray": `${c * share} ${c}`, transform: `rotate(-90 ${size / 2} ${size / 2})`,
  }));
  return root;
}

/**
 * Weekday x hour heatmap. cells: [{day (0 = Monday), hour, share (0..1 | null), n}].
 * Cells without enough data are hatched, not coloured as zero.
 */
export function heatmap({ cells, dayLabels, hourLabel = (h) => String(h), format = (v) => String(v), caption = "", color = "var(--bad)", nLabel = (n) => String(n) }) {
  const cell = 22;
  const gap = 3;
  const left = 44;
  const top = 18;
  const width = left + 24 * (cell + gap);
  const height = top + 7 * (cell + gap);
  const box = el("figure", "chart heat");
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": caption, class: "chart-svg heat-svg" });
  const defs = svg("defs");
  const pattern = svg("pattern", { id: "heat-hatch", width: 6, height: 6, patternUnits: "userSpaceOnUse", patternTransform: "rotate(45)" });
  pattern.append(svg("line", { x1: 0, y1: 0, x2: 0, y2: 6, class: "heat-hatch" }));
  defs.append(pattern);
  root.append(defs);
  const top_ = Math.max(0.05, ...cells.map((c) => c.share ?? 0));
  for (let h = 0; h < 24; h += 3) {
    const label = svg("text", { x: left + h * (cell + gap) + cell / 2, y: 12, class: "chart-axis", "text-anchor": "middle" });
    label.textContent = hourLabel(h);
    root.append(label);
  }
  dayLabels.forEach((d, i) => {
    const label = svg("text", { x: left - 8, y: top + i * (cell + gap) + cell / 2 + 4, class: "chart-axis", "text-anchor": "end" });
    label.textContent = d;
    root.append(label);
  });
  cells.forEach((c) => {
    const rect = svg("rect", {
      x: left + c.hour * (cell + gap), y: top + c.day * (cell + gap), width: cell, height: cell, rx: 4,
      class: c.share === null ? "heat-cell empty" : "heat-cell",
      style: c.share === null ? "" : `--c:${color};--a:${Math.round(8 + (c.share / top_) * 92)}%`,
    });
    const tip = svg("title");
    tip.textContent = `${dayLabels[c.day]} ${hourLabel(c.hour)}: ${c.share === null ? "–" : format(c.share)} (${nLabel(c.n)})`;
    rect.append(tip);
    root.append(rect);
  });
  box.append(root);
  box.append(hiddenTable(caption, ["", ...Array.from({ length: 24 }, (_, h) => hourLabel(h))],
    dayLabels.map((d, i) => [d, ...cells.filter((c) => c.day === i).sort((a, b) => a.hour - b.hour).map((c) => (c.share === null ? "–" : format(c.share)))])));
  return box;
}

/** Horizontal time axis with episodes as bars: items [{start, end (Date), label, cls}]. */
export function timeline({ from, to, items, ticks = [], caption = "", width = 640 }) {
  const height = 54;
  const pad = 8;
  const span = Math.max(1, to - from);
  const x = (d) => pad + ((d - from) / span) * (width - pad * 2);
  const box = el("figure", "chart tl");
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": caption, class: "chart-svg" });
  root.append(svg("rect", { x: pad, y: 10, width: width - pad * 2, height: 18, rx: 6, class: "tl-base" }));
  items.forEach((it) => {
    const x0 = x(Math.max(from, it.start));
    const x1 = x(Math.min(to, it.end));
    const rect = svg("rect", { x: x0, y: 10, width: Math.max(2.5, x1 - x0), height: 18, rx: 3, class: `tl-item ${it.cls || ""}` });
    const tip = svg("title");
    tip.textContent = it.label;
    rect.append(tip);
    root.append(rect);
  });
  ticks.forEach(([at, label]) => {
    root.append(svg("line", { x1: x(at), x2: x(at), y1: 30, y2: 35, class: "chart-grid" }));
    const text = svg("text", { x: x(at), y: 48, class: "chart-axis", "text-anchor": "middle" });
    text.textContent = label;
    root.append(text);
  });
  box.append(root);
  box.append(hiddenTable(caption, ["", ""], items.map((it) => [it.label, ""])));
  return box;
}

/** Grouped horizontal bars: groups [{label, bars: [{name, value, color}]}]. */
export function groupedBars({ groups, format = (v) => String(v), caption = "", max = null }) {
  const all = groups.flatMap((g) => g.bars.map((b) => b.value ?? 0));
  const top = max ?? Math.max(0.0001, ...all);
  const wrap = el("div", "gbars");
  wrap.setAttribute("role", "group");
  wrap.setAttribute("aria-label", caption);
  groups.forEach((g) => {
    const block = el("div", "gbar-group");
    block.append(el("div", "gbar-label", g.label));
    g.bars.forEach((b) => {
      const row = el("div", "gbar-row");
      const track = el("span", "bar-track");
      const fill = el("span", "bar-fill");
      fill.style.setProperty("--c", b.color || "var(--accent)");
      fill.style.setProperty("--w", `${b.value === null || b.value === undefined ? 0 : Math.max(1.5, (b.value / top) * 100)}%`);
      track.append(fill);
      row.append(el("span", "gbar-name", b.name), track, el("span", "bar-value", b.value === null || b.value === undefined ? "–" : format(b.value)));
      if (b.note) row.title = b.note;
      block.append(row);
    });
    wrap.append(block);
  });
  return wrap;
}
