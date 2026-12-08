// Departure board for one station on a line page: the next trains each way, live predictions
// matched to the timetable (on time / late / early), then scheduled-only trains beyond what the
// live feed covers, with how fresh the data is. Refreshes itself while the page is visible.
//   GET /api/lines/<route>/board/?station=ID

import { bullet, el, icon, routeText } from "./components.js";
import { locale, t } from "./i18n.js";
import { getJSON } from "./shell.js";

export const REFRESH_MS = 30 * 1000;
const TICK_MS = 1000;
const SOON_SECONDS = 90;

const clock = (epoch) => new Date(epoch * 1000).toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" });

/** Minutes until `at` (epoch s), never negative. */
export const minutesUntil = (at, now = Date.now() / 1000) => Math.max(0, Math.round((at - now) / 60));

/** Delay chip text and class for a departure, or null when we don't know. */
export function punctuality(dep) {
  if (dep.source !== "live" || dep.delay === null || dep.delay === undefined) return null;
  const min = Math.round(Math.abs(dep.delay) / 60);
  if (dep.punctuality === "late") return { cls: "late", text: t("ld.lateBy", { min }) };
  if (dep.punctuality === "early") return { cls: "early", text: t("ld.earlyBy", { min }) };
  return { cls: "ok", text: t("ld.onTime") };
}

export function createBoard({ route, mount, stations, initial, onStation }) {
  let station = initial;
  let direction = "both";
  let data = null;
  let fetchedAt = 0;
  let timer = null;

  const box = el("div", "lb");
  const head = el("div", "lb-head");
  const pick = el("label", "lb-pick");
  pick.append(el("span", "visually-hidden", t("lp.pickStation")));
  const select = el("select", "field");
  stations.forEach((s) => {
    const o = el("option", null, s.name);
    o.value = s.id;
    select.append(o);
  });
  select.value = station;
  pick.append(select);
  const seg = el("div", "seg lb-dir");
  seg.setAttribute("role", "group");
  seg.setAttribute("aria-label", t("ld.direction"));
  head.append(pick, seg);
  const alerts = el("div", "lb-alerts");
  const list = el("div", "lb-cols");
  const foot = el("p", "lb-foot meta");
  foot.setAttribute("aria-live", "polite");
  box.append(head, alerts, list, foot);
  mount.replaceChildren(box);

  function segButtons() {
    const opts = [["both", t("ld.bothWays")], ["N", data?.toward?.N ? t("lp.toward", { place: data.toward.N }) : "▲"], ["S", data?.toward?.S ? t("lp.toward", { place: data.toward.S }) : "▼"]];
    seg.replaceChildren(...opts.map(([v, label]) => {
      const b = el("button", null, label);
      b.type = "button";
      b.setAttribute("aria-pressed", String(v === direction));
      b.addEventListener("click", () => { direction = v; segButtons(); draw(); });
      return b;
    }));
  }

  function row(dep) {
    const li = el("li", `lb-row ${dep.source}`);
    const mins = minutesUntil(dep.at);
    const count = el("strong", `lb-count${dep.at - Date.now() / 1000 <= SOON_SECONDS ? " soon" : ""}`, mins === 0 ? t("arrivals.now") : String(mins));
    count.dataset.at = dep.at;
    const unit = el("span", "lb-unit", mins === 0 ? "" : t("ld.min"));
    const when = el("div", "lb-when");
    when.append(count, unit);
    const what = el("div", "lb-what");
    const top = el("div", "lb-dest");
    top.append(bullet(dep.route, "small"), el("span", null, dep.toward));
    if (dep.express) top.append(el("span", "lp-kind express", t("trains.express")));
    const meta = el("div", "lb-meta");
    meta.append(el("span", `lb-src ${dep.source}`, t(dep.source === "live" ? "ld.live" : "ld.scheduled")));
    meta.append(el("span", null, clock(dep.at)));
    const p = punctuality(dep);
    if (p) {
      meta.append(el("span", `lb-delay ${p.cls}`, p.text));
      if (dep.scheduled && p.cls !== "ok") meta.append(el("span", "meta", t("ld.schedAt", { time: clock(dep.scheduled) })));
    }
    what.append(top, meta);
    li.append(when, what);
    return li;
  }

  function draw() {
    if (!data) return;
    const dirs = direction === "both" ? ["N", "S"] : [direction];
    list.classList.toggle("single", dirs.length === 1);
    list.replaceChildren(...dirs.map((dir) => {
      const col = el("section", "lb-col");
      const h = el("h3", null);
      h.append(icon(dir === "N" ? "arrow-up" : "arrow-down"), document.createTextNode(t("lp.toward", { place: data.toward[dir] || "" })));
      col.append(h);
      const deps = data.departures[dir] || [];
      if (!deps.length) col.append(el("p", "meta", data.live || data.timetable ? t("ld.noDepartures") : t("arrivals.unavailable")));
      else {
        const ul = el("ul", "lb-list");
        deps.forEach((dep) => ul.append(row(dep)));
        col.append(ul);
      }
      return col;
    }));
    const here = (data.alerts || []).filter((a) => a.here);
    const other = (data.alerts || []).filter((a) => !a.here);
    alerts.replaceChildren(...[...here, ...other].slice(0, 3).map((a) => {
      const div = el("div", `lb-alert${a.here ? " here" : ""}`);
      div.append(icon("triangle-alert"));
      const p = el("p");
      p.append(routeText(a.header));
      div.append(p);
      return div;
    }));
    tick();
  }

  function tick() {
    list.querySelectorAll(".lb-count").forEach((n) => {
      const at = Number(n.dataset.at);
      const mins = minutesUntil(at);
      n.textContent = mins === 0 ? t("arrivals.now") : String(mins);
      n.classList.toggle("soon", at - Date.now() / 1000 <= SOON_SECONDS);
      n.nextElementSibling.textContent = mins === 0 ? "" : t("ld.min");
    });
    if (!data) return;
    const since = Math.round((Date.now() - fetchedAt) / 1000);
    const parts = [];
    if (data.live) {
      parts.push(t("ld.liveFrom", { sec: (data.feed_age ?? 0) + since }));
    } else {
      parts.push(t(data.stale ? "ld.offlineBoard" : data.timetable ? "ld.noLiveTimetable" : "arrivals.unavailable"));
    }
    parts.push(t("ld.refreshIn", { sec: Math.max(0, Math.round((REFRESH_MS - (Date.now() - fetchedAt)) / 1000)) }));
    foot.replaceChildren(el("span", `lb-dot${data.live ? " live" : ""}`), document.createTextNode(parts.join(" · ")));
  }

  async function load() {
    if (!station) return;
    try {
      const fresh = await getJSON(`/api/lines/${encodeURIComponent(route)}/board/?station=${encodeURIComponent(station)}`, { retries: 0 });
      if (fresh.station.id !== station) return;
      if (fresh.stale) { // a saved copy while offline: drop the old live predictions, keep the timetable
        fresh.live = false;
        for (const dir of Object.keys(fresh.departures)) {
          fresh.departures[dir] = fresh.departures[dir].filter((d) => d.source === "scheduled" && d.at > Date.now() / 1000);
        }
      }
      data = fresh;
      fetchedAt = Date.now();
      segButtons();
      draw();
    } catch (_) {
      if (!data) list.replaceChildren(el("p", "meta", t("arrivals.unavailable")));
    }
  }

  select.addEventListener("change", () => { setStation(select.value); onStation?.(select.value); });

  function setStation(id) {
    if (!id) return;
    station = id;
    select.value = id;
    data = null;
    list.replaceChildren(el("div", "skeleton lx-skel"));
    load();
  }

  segButtons();
  load();
  timer = setInterval(() => { if (!document.hidden) load(); }, REFRESH_MS);
  setInterval(tick, TICK_MS);
  return { setStation, redraw: () => { segButtons(); draw(); }, get station() { return station; }, stop: () => clearInterval(timer) };
}
