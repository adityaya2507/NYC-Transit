// The route diagram on a line page: every station top (north) to bottom (south), branches in
// their own lanes, one column per service pattern (local / express / skip-stop, from the MTA
// timetable) and the line's trains moving along it from the live feed.
//
// Layout maths are pure functions (exported for tests); render() draws into a container and
// returns an object to update trains and the time-of-day filter without redrawing everything.

import { LINE_COLORS, bullet, el, icon } from "./components.js";
import { t, tn } from "./i18n.js";

export const ROW_H = 40;
export const LANE_W = 34;
export const LANE_X0 = 30;
export const TRAIN_OFFSET = 12; // northbound trains ride left of the track, southbound right
const NS = "http://www.w3.org/2000/svg";
const MAX_PROGRESS = 0.97; // a moving train never sits exactly on the next station's dot
const MIN_HOP_SECONDS = 20;

export const laneX = (lane) => LANE_X0 + lane * LANE_W;
export const rowY = (i) => i * ROW_H + ROW_H / 2;
export const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

/** Station id -> row index. */
export const rowIndex = (rows) => new Map(rows.map((r, i) => [r.id, i]));

/** SVG path data for the trunk and every branch (curving off and back onto their parent lane). */
export function trackPaths(d) {
  const rows = d.rows;
  const paths = [];
  if (d.trunk && rows.length) paths.push({ lane: 0, d: `M${laneX(0)},${rowY(d.trunk.first)} L${laneX(0)},${rowY(d.trunk.last)}` });
  for (const b of d.branches || []) {
    const xl = laneX(b.lane);
    let path;
    if (b.join_north !== null && b.join_north !== undefined) {
      const xp = laneX(rows[b.join_north].lane);
      const y0 = rowY(b.join_north);
      const y1 = rowY(b.first);
      path = `M${xp},${y0} C${xp},${(y0 + y1) / 2} ${xl},${(y0 + y1) / 2} ${xl},${y1}`;
    } else {
      path = `M${xl},${rowY(b.first)}`;
    }
    path += ` L${xl},${rowY(b.last)}`;
    if (b.join_south !== null && b.join_south !== undefined) {
      const xp = laneX(rows[b.join_south].lane);
      const y0 = rowY(b.last);
      const y1 = rowY(b.join_south);
      path += ` C${xl},${(y0 + y1) / 2} ${xp},${(y0 + y1) / 2} ${xp},${y1}`;
    }
    paths.push({ lane: b.lane, d: path });
  }
  return paths;
}

/** Where a train is drawn at `now` (epoch seconds): {x, y} on the track, or null if it isn't on this diagram. */
export function trainPoint(train, index, rows, now) {
  const ni = index.get(train.next?.id);
  if (ni === undefined) return null;
  const at = { x: laneX(rows[ni].lane), y: rowY(ni) };
  if (train.status === "at_station" || !train.prev) return at;
  const pi = index.get(train.prev.id);
  if (pi === undefined) return at;
  const span = Math.max(MIN_HOP_SECONDS, train.reach - train.leave);
  const f = clamp((now - train.leave) / span, 0, MAX_PROGRESS);
  return {
    x: laneX(rows[pi].lane) + (at.x - laneX(rows[pi].lane)) * f,
    y: rowY(pi) + (at.y - rowY(pi)) * f,
  };
}

/** Is a service column running at a day type and time band, and how often (trains/hour, busiest direction)? */
export function columnState(col, dayType, band) {
  const key = `${dayType}:${band}`;
  const perHour = Math.max(0, ...Object.values(col.per_hour || {}).map((byDir) => byDir[key] || 0));
  return { running: perHour > 0, perHour };
}

/** Station ids some running column stops at (null when we don't know: no timetable columns). */
export function servedNow(d, dayType, band) {
  const running = (d.columns || []).filter((c) => columnState(c, dayType, band).running);
  if (!(d.columns || []).length) return null;
  return new Set(running.flatMap((c) => c.stops));
}

/** For one column, the rows it runs through without stopping (between two of its stops, on its own track). */
export function passThrough(col, index, rows) {
  const at = col.stops.map((id) => index.get(id)).filter((i) => i !== undefined).sort((a, b) => a - b);
  const out = new Set();
  for (let k = 0; k + 1 < at.length; k += 1) {
    const [a, b] = [at[k], at[k + 1]];
    for (let i = a + 1; i < b; i += 1) {
      if (rows[i].lane === rows[a].lane || rows[i].lane === rows[b].lane) out.add(i);
    }
  }
  return out;
}

/** How a column is described: "local", "express" or "skip_stop". */
export const columnKind = (col) => (col.skip_stop ? "skip_stop" : col.express ? "express" : "local");

function svg(tag, attrs = {}) {
  const node = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, String(v));
  return node;
}

function labelledIcon(name, label) {
  const i = icon(name);
  i.setAttribute("aria-hidden", "false");
  i.setAttribute("role", "img");
  i.setAttribute("aria-label", label);
  i.title = label;
  return i;
}

/**
 * Draw the diagram. opts: {route, data, dayType, band, direction ("both"|"N"|"S"), affected (Set ids),
 * plannedSoon (Set ids), onStation(id), onTrain(train)}.
 */
export function render(container, opts) {
  const d = opts.data;
  const rows = d.rows;
  const index = rowIndex(rows);
  const color = LINE_COLORS[opts.route] || "#808183";
  const width = laneX(Math.max(0, d.lane_count - 1)) + LANE_X0;
  const height = rows.length * ROW_H;
  const cols = d.columns || [];

  const root = el("div", "ld");
  root.style.setProperty("--ld-track", `${width}px`);
  root.style.setProperty("--ld-cols", String(cols.length));
  root.style.setProperty("--ld-row", `${ROW_H}px`);

  // Column headers (sticky above the rows).
  const head = el("div", "ld-head");
  head.append(el("span", "ld-head-track"), el("span", "ld-head-name", t("ld.station")));
  const colHeads = cols.map((c) => {
    const h = el("span", "ld-colhead");
    h.append(bullet(c.route, "tiny"));
    const kind = columnKind(c);
    h.append(el("b", null, t(`ld.kindShort.${kind}`)));
    if (c.dirs.length === 1) h.append(icon(c.dirs[0] === "N" ? "arrow-up" : "arrow-down"));
    h.title = columnTitle(c);
    h.setAttribute("role", "img");
    h.setAttribute("aria-label", columnTitle(c));
    return h;
  });
  const colWrap = el("span", "ld-head-cols");
  colWrap.append(...colHeads);
  head.append(colWrap);

  const body = el("div", "ld-body");
  body.style.height = `${height}px`;

  // Track (SVG) + stations.
  const track = svg("svg", { class: "ld-svg", width, height, viewBox: `0 0 ${width} ${height}`, "aria-hidden": "true" });
  track.style.setProperty("--c", color);
  const highlight = svg("path", { class: "ld-route-hl", d: "" });
  for (const p of trackPaths(d)) track.append(svg("path", { d: p.d, class: `ld-rail${p.lane ? " branch" : ""}` }));
  track.append(highlight);
  const dots = rows.map((r, i) => {
    const big = r.terminal;
    const node = svg("circle", {
      cx: laneX(r.lane), cy: rowY(i), r: big ? 7.5 : r.transfers.length ? 6.5 : 5,
      class: `ld-dot${r.transfers.length ? " xfer" : ""}${big ? " end" : ""}`,
    });
    track.append(node);
    return node;
  });
  body.append(track);

  // One row per station.
  const rowEls = rows.map((r, i) => {
    const row = el("div", "ld-row");
    row.style.top = `${i * ROW_H}px`;
    row.dataset.id = r.id;
    const name = el("div", "ld-name");
    const link = document.createElement("a");
    link.href = `/station/${encodeURIComponent(r.id)}/`;
    link.textContent = r.name;
    link.title = r.service && r.service !== "all_times" ? `${r.name} · ${t(`strip.svc.${r.service}`)}` : r.name;
    name.append(link);
    const extra = el("span", "ld-extra");
    if (r.ada === "full") extra.append(labelledIcon("accessibility", t("strip.adaFull")));
    else if (r.ada === "partial") extra.append(labelledIcon("accessibility", t("strip.adaPartial")));
    r.transfers.slice(0, 7).forEach((x) => {
      const a = document.createElement("a");
      a.href = `/lines/${encodeURIComponent(x)}/`;
      a.className = "ld-xfer";
      a.append(bullet(x, "tiny"));
      a.setAttribute("aria-label", t("ld.goToLine", { line: x }));
      extra.append(a);
    });
    if (r.transfers.length > 7) extra.append(el("span", "meta", `+${r.transfers.length - 7}`));
    const warn = el("span", "ld-warn");
    extra.append(warn);
    name.append(extra);
    if (r.service && r.service !== "all_times") name.append(el("span", "ld-svc", t(`strip.svc.${r.service}`)));
    const go = el("button", "ld-board-btn");
    go.type = "button";
    go.append(icon("clock"));
    go.setAttribute("aria-label", t("ld.departuresAt", { place: r.name }));
    go.title = t("ld.departuresAt", { place: r.name });
    go.addEventListener("click", () => opts.onStation?.(r.id));
    const cells = el("span", "ld-cells");
    row.append(el("span", "ld-row-track"), name, go, cells);
    body.append(row);
    return { row, cells, warn };
  });

  // Service columns: a dot where the pattern stops, a thin line where it runs through.
  const through = cols.map((c) => passThrough(c, index, rows));
  rows.forEach((r, i) => {
    cols.forEach((c, k) => {
      const cell = el("span", "ld-cell");
      cell.style.setProperty("--c", LINE_COLORS[c.route] || color);
      if (c.stops.includes(r.id)) cell.classList.add("stop");
      else if (through[k].has(i)) cell.classList.add("pass");
      rowEls[i].cells.append(cell);
    });
  });

  const trainLayer = el("div", "ld-trains");
  body.append(trainLayer);
  root.append(head, body);
  container.replaceChildren(root);

  const markers = new Map();
  let trains = [];
  let selected = null;
  let state = { dayType: opts.dayType, band: opts.band, direction: opts.direction || "both" };

  function applyTime() {
    const served = servedNow(d, state.dayType, state.band);
    cols.forEach((c, k) => {
      const s = columnState(c, state.dayType, state.band);
      colHeads[k].classList.toggle("off", !s.running);
      rowEls.forEach((r) => r.cells.children[k].classList.toggle("off", !s.running));
    });
    rows.forEach((r, i) => {
      const noService = served !== null && !served.has(r.id);
      rowEls[i].row.classList.toggle("no-service", noService);
      dots[i].classList.toggle("no-service", noService);
    });
  }

  function applyAlerts(affected = new Set(), soon = new Set()) {
    rows.forEach((r, i) => {
      const bad = affected.has(r.id);
      const planned = !bad && soon.has(r.id);
      rowEls[i].row.classList.toggle("affected", bad);
      rowEls[i].row.classList.toggle("planned", planned);
      dots[i].classList.toggle("affected", bad);
      rowEls[i].warn.replaceChildren(bad ? labelledIcon("triangle-alert", t("ld.affected")) : planned ? labelledIcon("calendar", t("lp.stopPlanned")) : "");
    });
  }

  function markerFor(train) {
    let m = markers.get(train.id);
    if (!m) {
      m = el("button", "ld-train");
      m.type = "button";
      m.addEventListener("click", () => opts.onTrain?.(trains.find((x) => x.id === m.dataset.id)));
      trainLayer.append(m);
      markers.set(train.id, m);
      m.classList.add("new");
      requestAnimationFrame(() => m.classList.remove("new"));
    }
    m.dataset.id = train.id;
    m.style.setProperty("--c", LINE_COLORS[train.route] || color);
    m.classList.toggle("dir-n", train.dir === "N");
    m.classList.toggle("stale", Boolean(train.stale));
    m.classList.toggle("late", train.punctuality === "late");
    m.classList.toggle("sister", train.route !== opts.route);
    m.classList.toggle("express", Boolean(train.express));
    m.replaceChildren(icon(train.dir === "N" ? "arrow-up" : "arrow-down"), el("span", "ld-train-r", train.route));
    m.setAttribute("aria-label", trainLabel(train));
    m.title = trainLabel(train);
    return m;
  }

  function place(now) {
    for (const train of trains) {
      const m = markers.get(train.id);
      if (!m) continue;
      const p = trainPoint(train, index, rows, now);
      const show = p && (state.direction === "both" || state.direction === train.dir);
      m.hidden = !show;
      if (!show) continue;
      const x = p.x + (train.dir === "N" ? -TRAIN_OFFSET : TRAIN_OFFSET);
      m.style.transform = `translate(${x.toFixed(1)}px, ${p.y.toFixed(1)}px) translate(-50%, -50%)`;
    }
  }

  function setTrains(list, now) {
    trains = list || [];
    const keep = new Set(trains.map((x) => x.id));
    for (const [id, m] of markers) if (!keep.has(id)) { m.remove(); markers.delete(id); }
    trains.forEach(markerFor);
    place(now);
    select(selected && keep.has(selected) ? selected : null, now);
  }

  function select(id) {
    selected = id;
    for (const [tid, m] of markers) m.classList.toggle("selected", tid === id);
    const train = trains.find((x) => x.id === id);
    rowEls.forEach(({ row }) => row.classList.remove("ahead"));
    if (!train) { highlight.setAttribute("d", ""); return; }
    const ahead = train.upcoming.map((s) => index.get(s.id)).filter((i) => i !== undefined);
    ahead.forEach((i) => rowEls[i].row.classList.add("ahead"));
    if (ahead.length) {
      const pts = ahead.map((i) => `${laneX(rows[i].lane)},${rowY(i)}`);
      highlight.setAttribute("d", `M${pts.join(" L")}`);
    }
  }

  function scrollToStation(id) {
    const i = index.get(id);
    if (i === undefined) return;
    rowEls[i].row.classList.add("flash");
    setTimeout(() => rowEls[i].row.classList.remove("flash"), 1600);
  }

  applyTime();
  applyAlerts(opts.affected, opts.plannedSoon);
  return {
    setTrains, place, select, scrollToStation, applyAlerts,
    setTime(dayType, band) { state = { ...state, dayType, band }; applyTime(); },
    setDirection(direction) { state.direction = direction; place(Date.now() / 1000); },
    rowOf: (id) => rowEls[index.get(id)]?.row,
  };
}

export function columnTitle(c) {
  const parts = [`${c.route} · ${t(`ld.kind.${columnKind(c)}`)}`, t("ld.colSpan", { a: c.first, b: c.last })];
  if (c.skipped_count) parts.push(tn("lp.skips", c.skipped_count));
  if (c.dirs.length === 1) parts.push(t(c.dirs[0] === "N" ? "ld.northOnly" : "ld.southOnly"));
  return parts.join(" · ");
}

export function trainLabel(train) {
  const parts = [t("trains.title", { line: train.route, place: train.toward })];
  parts.push(train.status === "at_station" ? t("trains.atStation", { place: train.next.name }) : t("lp.nextStop", { place: train.next.name }));
  if (train.punctuality === "late") parts.push(t("ld.lateBy", { min: Math.round(train.delay / 60) }));
  else if (train.punctuality === "on_time") parts.push(t("ld.onTime"));
  return parts.join(" · ");
}
