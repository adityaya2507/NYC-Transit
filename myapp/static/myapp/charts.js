// Small, dependency-free SVG charts for the Lines pages.
// Every chart also renders a visually hidden table with the same numbers (screen readers),
// draws gaps (not zeros) where there isn't enough data, and follows the page's colours.

import { el } from "./components.js";

const NS = "http://www.w3.org/2000/svg";
const PAD = { top: 12, right: 12, bottom: 26, left: 40 };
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
export function lineChart({ labels, series, format = (v) => String(v), caption = "", max = null, height = 200 }) {
  const width = 640;
  const box = el("figure", "chart");
  const all = series.flatMap((s) => s.values).filter((v) => v !== null && v !== undefined);
  const top = max ?? Math.max(0.0001, ...all) * 1.1;
  const x = (i) => PAD.left + (labels.length <= 1 ? 0 : (i / (labels.length - 1)) * (width - PAD.left - PAD.right));
  const y = (v) => PAD.top + (1 - v / top) * (height - PAD.top - PAD.bottom);
  const root = svg("svg", { viewBox: `0 0 ${width} ${height}`, role: "img", "aria-label": caption, class: "chart-svg" });
  for (let i = 0; i <= TICKS; i += 1) {
    const v = (top * i) / TICKS;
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
        area += `M${x(run[0][0])},${y(0)} ` + run.map(([i, v]) => `L${x(i)},${y(v)}`).join(" ") + ` L${x(run[run.length - 1][0])},${y(0)} Z `;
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
