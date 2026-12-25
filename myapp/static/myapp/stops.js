// Stops page: a strip map for each line, like the ones inside MTA trains.
//   One vertical line in the line's colour, every station in order (north/far end at the top),
//   a marker that says when the train stops there (all times, except late nights, late nights
//   only, rush hours only, weekdays only), transfers inside the station, accessibility, live
//   elevator outages, stations named in current alerts, and branches. Each station links to
//   its own page.
//
//   /api/line/<route>/      stops, branches, transfers, accessibility, service times (transit.py)
//   /api/status/            how each line is running
//   /api/alerts/?route=X&active=1, /api/elevators/   what's wrong right now

import { LINE_COLORS, LINE_ORDER, LIRR_LINES, bullet, el, icon, isLirr, longName, routeText, statusWord } from "./components.js";
import { severity } from "./geo.js";
import { t, tStatus } from "./i18n.js";
import "./i18n-lines.js"; // the Status pages' sub-navigation labels
import { getJSON, initShell, markReady } from "./shell.js";
import { stationOutages } from "./stations.js";
import { replaceUrl } from "./url-state.js";

const LIRR_ORDER = Object.keys(LIRR_LINES);
const SERVICES = ["all_times", "no_late_nights", "late_nights", "rush_hours", "weekdays", "part_time"];
const $ = (id) => document.getElementById(id);
const cache = new Map(); // route -> {line, alerts}
let statuses = {};
let outages = [];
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
    chip.addEventListener("click", () => choose(route));
    return chip;
  }));
}

/** Stations an active alert names, matched on whole station names only (never fuzzy). */
function namedInAlerts(alerts, stops) {
  const named = new Map();
  const texts = alerts.map((a) => ({ a, text: ` ${(a.header || "").toLowerCase()} ` }));
  for (const stop of stops) {
    const name = stop.name.toLowerCase();
    if (name.length < 4) continue;
    const hit = texts.find(({ text }) => {
      const at = text.indexOf(name);
      if (at < 0) return false;
      const before = text[at - 1], after = text[at + name.length];
      return !/[a-z0-9]/.test(before) && !/[a-z0-9]/.test(after);
    });
    if (hit) named.set(stop.id, hit.a);
  }
  return named;
}

function marker(stop) {
  const mark = el("span", `strip-mark svc-${stop.service}${stop.terminal ? " terminal" : ""}`);
  mark.setAttribute("aria-hidden", "true");
  return mark;
}

function stopRow(route, stop, ctx) {
  const li = el("li", `strip-stop svc-${stop.service}${stop.terminal ? " terminal" : ""}`);
  const link = el("a", "strip-link");
  const lirr = isLirr(route) || stop.id.startsWith("L");
  link.href = lirr ? `/map/?station=${encodeURIComponent(stop.id)}` : `/station/${encodeURIComponent(stop.id)}/`;
  const name = el("span", "strip-name", stop.name);
  const facts = el("span", "strip-facts");
  const spoken = [stop.name];
  if (stop.service !== "all_times" && ctx.serviceKnown) {
    facts.append(el("span", `strip-tag svc-${stop.service}`, t(`strip.svc.${stop.service}`)));
    spoken.push(t(`strip.svc.${stop.service}`));
  }
  if (stop.ada === "full" || stop.ada === "partial") {
    const ada = el("span", `strip-ada ${stop.ada}`);
    ada.append(icon("accessibility"));
    ada.title = t(stop.ada === "full" ? "strip.adaFull" : "strip.adaPartial");
    ada.append(el("span", "visually-hidden", ada.title));
    facts.append(ada);
    spoken.push(ada.title);
  }
  const down = !lirr && ctx.outagesFor(stop);
  if (down) {
    facts.append(el("span", "strip-alert bad", t("strip.elevatorOut")));
    spoken.push(t("strip.elevatorOut"));
  }
  const alert = ctx.named.get(stop.id);
  if (alert) {
    const tag = el("span", `strip-alert ${severity(alert.type || "Service Change")}`, t("strip.inAlert"));
    tag.title = alert.header || "";
    facts.append(tag);
    spoken.push(t("strip.inAlert"));
  }
  const transfers = el("span", "strip-transfers");
  stop.transfers.forEach((r) => transfers.append(bullet(r, "small")));
  if (stop.transfers.length) spoken.push(t("strip.changeTo", { lines: stop.transfers.map(longName).join(", ") }));
  const text = el("span", "strip-text");
  text.append(name);
  if (stop.joined?.length) text.append(el("span", "strip-joined meta", t("strip.via", { place: stop.joined.join(", ") })));
  text.append(facts);
  link.append(marker(stop), text, transfers);
  link.setAttribute("aria-label", spoken.join(". "));
  li.append(link);
  return li;
}

function strip(route, stops, ctx, branch = null) {
  const ol = el("ol", `strip${branch ? " strip-branch" : ""}`);
  ol.style.setProperty("--line", LINE_COLORS[route] || "#808183");
  [...stops].reverse().forEach((stop) => ol.append(stopRow(route, stop, ctx)));
  return ol;
}

function legend(serviceKnown) {
  const box = el("details", "strip-legend legend");
  box.open = window.matchMedia?.("(min-width: 900px)").matches ?? false;
  const summary = el("summary");
  summary.append(el("span", "section-title", t("map.legend")));
  box.append(summary);
  const list = el("ul");
  for (const svc of serviceKnown ? SERVICES : ["all_times"]) {
    const li = el("li");
    const mark = el("span", `strip-mark svc-${svc}`);
    mark.setAttribute("aria-hidden", "true");
    li.append(mark, el("span", null, t(serviceKnown ? `strip.svc.${svc}` : "strip.stop")));
    list.append(li);
  }
  const ada = el("li");
  const adaIcon = el("span", "strip-ada full");
  adaIcon.append(icon("accessibility"));
  ada.append(adaIcon, el("span", null, t("strip.adaFull")));
  const swap = el("li");
  swap.append(bullet("A", "small"), el("span", null, t("strip.legendTransfer")));
  list.append(ada, swap);
  box.append(list);
  if (serviceKnown) box.append(el("p", "meta", t("strip.basis")));
  return box;
}

function render() {
  const box = $("stops-result");
  if (!current) { box.hidden = true; return; }
  box.hidden = false;
  const data = cache.get(current);
  if (!data) { box.replaceChildren(el("div", "skeleton skeleton-card")); return; }
  if (data.error) { box.replaceChildren(el("p", "empty", t("line.stopsFailed"))); return; }
  const { line, alerts } = data;
  const all = [...line.stops, ...line.branches.flatMap((b) => b.stops)];
  const ctx = {
    serviceKnown: Boolean(line.service_known),
    named: namedInAlerts(alerts, all),
    outagesFor: (stop) => stationOutages(outages, { outage_names: stop.outage_names || [stop.name], lines: stop.lines })
      .some((o) => !o.upcoming && o.type === "Elevator" && o.accessible_route),
  };

  const head = el("div", "stops-head");
  head.append(bullet(current, "big"));
  const titles = el("div");
  titles.append(el("h2", null, longName(current)));
  titles.append(el("p", "meta", [t("line.allStops", { n: all.length }), t("line.between", { a: line.south, b: line.north })].join(" · ")));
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

  const parts = [head, actions];
  if (alerts.length) {
    const list = el("ul", "strip-disruptions");
    alerts.slice(0, 4).forEach((a) => {
      const li = el("li", severity(a.type || "Service Change"));
      li.append(el("strong", null, tStatus(a.type || "Service Change")), document.createTextNode(" "));
      const p = el("span");
      p.append(routeText(a.header || ""));
      li.append(p);
      list.append(li);
    });
    const box2 = el("section", "strip-now");
    box2.setAttribute("aria-label", t("strip.now"));
    box2.append(el("h3", "sub-title", t("strip.now")), list);
    parts.push(box2);
  }
  const body = el("div", "strip-body");
  const map = el("div", "strip-map");
  map.append(el("p", "strip-end meta", t("strip.toward", { place: line.north })), strip(current, line.stops, ctx));
  line.branches.forEach((b) => {
    const joins = all.find((s) => s.id === b.joins);
    const title = el("h3", "branch-title");
    title.append(document.createTextNode(t("line.branch", { place: b.toward })));
    if (joins) title.append(el("span", "meta", ` · ${t("strip.joins", { place: joins.name })}`));
    map.append(title, strip(current, b.stops, ctx, b));
  });
  map.append(el("p", "strip-end meta", t("strip.toward", { place: line.south })));
  body.append(map, legend(ctx.serviceKnown));
  parts.push(body);
  box.replaceChildren(...parts);
}

async function choose(route) {
  current = route || null;
  const url = new URL(window.location.href);
  if (current) url.searchParams.set("line", current); else url.searchParams.delete("line");
  replaceUrl(url); // only when the line changed: no same-page navigation while loading (BUG-40)
  fillPicker();
  render();
  if (current && !cache.has(current)) {
    const wanted = current;
    try {
      const [line, alerts] = await Promise.all([
        getJSON(`/api/line/${encodeURIComponent(wanted)}/`),
        isLirr(wanted) ? Promise.resolve({ alerts: [] })
          : getJSON(`/api/alerts/?route=${encodeURIComponent(wanted)}&active=1`).catch(() => ({ alerts: [] })),
      ]);
      const active = (alerts.alerts || []).filter((a) => a.active !== false && severity(a.type || "Service Change") !== "good");
      cache.set(wanted, { line, alerts: active });
    } catch (_) {
      cache.set(wanted, { error: true });
    }
    if (current === wanted) render();
  }
}

$("stops-line").addEventListener("change", (event) => choose(event.target.value));
initShell({ onLanguage: () => { fillPicker(); render(); } });
Promise.allSettled([
  getJSON("/api/status/").then((data) => { statuses = data.routes || {}; }),
  getJSON("/api/elevators/").then((data) => { outages = data.outages || []; }),
]).then(() => { render(); markReady(); });
choose(new URLSearchParams(window.location.search).get("line"));
