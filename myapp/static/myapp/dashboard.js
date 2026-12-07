import {accessibilityText, LINE_COLORS, el, bullet, icon, longName, shortName, routeText, saveControl, alertPreview, equipmentReport} from "./components.js";
// NYC Transit Hub dashboard.
//   /api/status/      one status per line        -> headline + line grid
//   /api/alerts/      the MTA's service alerts   -> "What's wrong right now" + details
//   /api/elevators/   broken elevators/escalators -> details + accessibility badges
// Sign-in is in auth.js, saved lines in favorites.js.

import { savedStations, isStationSaved, stationPending, toggleStation } from "./favorites.js";
import { searchStations, stationAlerts, stationOutages } from "./stations.js";
import { signIn, signOut, startAuth } from "./auth.js";
import { applyStaticText, getLang, locale, setLang, t, tn, tStatus } from "./i18n.js";
import { favoriteRoutes, isFavorite, isPending, loadFavorites, onFavoritesChange, toggleFavorite } from "./favorites.js";
import { disablePush, enablePush, pushSupport, registerServiceWorker, updatePushLanguage } from "./push.js";
import { departuresFor, firstRide, getArrivals, loadCommute, optionCard, planTrip } from "./trip.js";
import { readAloudButton, spokenText } from "./a11y.js";
import { markReady } from "./shell.js";

const page = document.body.dataset.page || "lines";
const STATUS_URL = "/api/status/";
const ALERTS_URL = "/api/alerts/";
const ELEVATORS_URL = "/api/elevators/";
const REFRESH_MS = 60 * 1000; // the server only re-checks the MTA once a minute anyway
const TOAST_MS = 5000;
const lineStopsCache = new Map(); // route -> /api/line/ data
const stopsOpen = new Set(); // lines whose "all stops" list is open
let commutePlan = null;
const GOOD_SERVICE = "Good Service";
const ISSUES_ONLY_KEY = "nyc-transit-issues-only";
const NOTIFY_KEY = "nyc-transit-notify";
const MAX_HEADLINE_BULLETS = 6; // more than this and the headline just gives a count
// Informational alerts (e.g. an entrance closed): shown in a line's details, never as a problem.
// Keep in sync with INFO_ONLY_TYPES in myapp/mta.py.
const INFO_ONLY_TYPES = ["Station Notice"];
// All three shuttles use the same grey "S" bullet, so their tiles get a short name underneath.
const SHUTTLES = ["GS", "FS", "H"];
// The board is grouped by trunk line, like the MTA's own status boards. Anything else
// (6X, 7X...) joins the group of its base line.
const TRUNKS = [
  ["1", "2", "3"], ["4", "5", "6"], ["7"], ["A", "C", "E"], ["B", "D", "F", "M"], ["G"],
  ["J", "Z"], ["L"], ["N", "Q", "R", "W"], ["GS", "FS", "H"], ["SI"],
];

const $ = (id) => document.getElementById(id);
const els = {
  headline: $("headline"), updated: $("updated"), refresh: $("refresh"), warning: $("warning"),
  mine: $("mine"), mineList: $("mine-list"), notify: $("notify"), summary: $("summary"),
  problems: $("problems"), problemList: $("problem-list"),
  tiles: $("tiles"), issuesOnly: $("issues-only"), details: $("details"), toast: $("toast"),
  account: $("account"), signInBtn: $("sign-in"), me: $("me"), meName: $("me-name"),
  meAvatar: $("me-avatar"), signOutBtn: $("sign-out"),
};

let stations = [];
let catalogReady = false;
let authGeneration = 0;
let statuses = {}; // { A: { status: "Delays", alerts: 1, upcoming: 2 }, ... }
let activeAlerts = []; // alerts happening right now, all lines
let outages = []; // elevator/escalator outages, all lines
let equipmentWarning = "";
let selected = null; // { route, alerts } for the details panel
let authOn = false;
let user = null;
let saveAfterSignIn = null; // line the rider tried to save while signed out
let lastStatuses = null; // to notice when a saved line changes
let toastTimer = null;
let lastUpdated = null; // when the board last loaded, re-shown when the language changes

// ---------- small helpers ----------

const statusOf = (route) => statuses[route] || { status: GOOD_SERVICE, alerts: 0, upcoming: 0 };

function severity(status) {
  if (status === GOOD_SERVICE) return "good";
  if (INFO_ONLY_TYPES.includes(status)) return "info";
  return status.startsWith("Planned") ? "planned" : "bad";
}

const isProblem = (alert) => severity(alert.type || "Service Change") === "bad";

// The MTA sometimes posts the same message as separate alerts for different lines
// (one for the B, one for the Q). Show those as one row with all the lines on it.
function groupByMessage(alerts) {
  const groups = new Map();
  alerts.forEach((alert) => {
    const group = groups.get(alert.header) || { id: alert.id, header: alert.header, types: [], routes: [] };
    const type = alert.type || "Service change";
    if (!group.types.includes(type)) group.types.push(type);
    alert.routes.forEach((r) => { if (!group.routes.includes(r)) group.routes.push(r); });
    groups.set(alert.header, group);
  });
  return [...groups.values()];
}

// "Planned - Part Suspended" -> "Planned work", "Good Service" -> "Good service", "Delays" -> "Delays"
function statusWord(status) {
  if (severity(status) === "planned") return tStatus("Planned work");
  return tStatus(status.charAt(0) + status.slice(1).toLowerCase());
}

function elevatorsOut(route) {
  return outages.filter((o) => !o.upcoming && o.type === "Elevator" && o.lines.includes(route)).length;
}

function when(iso, withWeekday = true) {
  if (!iso) return null;
  return new Date(iso).toLocaleString(locale(), {
    ...(withWeekday ? { weekday: "short" } : {}), month: "short", day: "numeric", hour: "numeric", minute: "2-digit",
  });
}

function toast(text) {
  els.toast.textContent = text;
  els.toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (els.toast.hidden = true), TOAST_MS);
}

// Re-rendering swaps out buttons; put keyboard focus back where it was.
function keepFocus(render) {
  const key = document.activeElement && document.activeElement.dataset.key;
  render();
  if (key) document.querySelector(`[data-key="${CSS.escape(key)}"]`)?.focus();
}

async function getJSON(url) {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`server returned ${res.status}`);
  return res.json();
}

// ---------- headline: the whole subway in one sentence ----------

function renderHeadline() {
  if (page === "stations") return;
  const routes = Object.keys(statuses);
  if (!routes.length) return;
  const problems = new Map(); // "Delays" -> ["A", "C"]
  const planned = [];
  routes.forEach((r) => {
    const s = statuses[r].status;
    if (severity(s) === "bad") problems.set(s, [...(problems.get(s) || []), r]);
    if (severity(s) === "planned") planned.push(r);
  });

  const clause = (text, lines, kind) => {
    const span = el("span", `clause ${kind}`, text);
    if (lines.length > MAX_HEADLINE_BULLETS) span.append(t("headline.count", { n: lines.length }));
    else lines.forEach((r) => span.append(bullet(r, "inline")));
    span.append(t("headline.end"));
    return span;
  };
  const parts = [];
  problems.forEach((lines, status) => parts.push(clause(t("headline.on", { status: statusWord(status) }), lines, "bad")));
  if (planned.length) parts.push(clause(t("headline.on", { status: tStatus("Planned work") }), planned, "planned"));
  const good = routes.length - planned.length - [...problems.values()].flat().length;
  if (!parts.length) parts.push(el("span", "clause good", t("headline.allGood")));
  else if (good) parts.push(el("span", "clause good", t("headline.restGood")));
  els.headline.replaceChildren(...parts);
}

// ---------- summary chips: the counts at a glance ----------

function renderSummary() {
  if (!els.summary) return;
  const routes = Object.keys(statuses);
  els.summary.hidden = page === "stations" || !routes.length;
  if (els.summary.hidden) return;
  const count = (kind) => routes.filter((r) => severity(statuses[r].status) === kind).length;
  const elevators = outages.filter((o) => !o.upcoming && o.type === "Elevator").length;
  const chips = [];
  const bad = count("bad");
  const planned = count("planned");
  if (bad) chips.push(el("span", "chip bad", tn("summary.problems", bad)));
  if (planned) chips.push(el("span", "chip planned", tn("summary.planned", planned)));
  chips.push(el("span", "chip good", tn("summary.good", routes.length - bad - planned)));
  if (elevators) chips.push(el("span", "chip access", tn("elevatorsOut", elevators)));
  els.summary.replaceChildren(...chips);
}

// ---------- your saved lines ----------

function lineRow(route) {
  const info = statusOf(route);
  const row = el("button", `line-row ${severity(info.status)}`);
  row.type = "button";
  row.dataset.key = `mine-${route}`;
  row.append(bullet(route));
  const text = el("span", "line-row-text");
  text.append(el("span", "line-row-status", statusWord(info.status)));
  const out = elevatorsOut(route);
  if (out) text.append(el("span", "line-row-note", tn("elevatorsOut", out)));
  row.append(text);
  row.setAttribute("aria-label", t("line.showDetails", { name: longName(route), status: statusWord(info.status) }));
  row.addEventListener("click", () => selectLine(route));
  return row;
}

function renderMine() {
  els.mine.hidden = page === "stations" || !(authOn && user);
  if (els.mine.hidden) return;
  const routes = favoriteRoutes();
  els.mineList.replaceChildren(
    ...(routes.length
      ? routes.map(lineRow)
      : [el("p", "empty", t("mineEmpty"))]),
  );
  els.notify.replaceChildren(icon(notifyOn() ? "bell" : "bell-off"), document.createTextNode(notifyOn() ? t("alertsOn") : t("getAlerts")));
  els.notify.setAttribute("aria-pressed", String(notifyOn()));
}

// ---------- what's wrong right now ----------

function renderProblems() {
  if (page === "stations") { els.problems.hidden = true; return; }
  const now = groupByMessage(activeAlerts.filter((a) => isProblem(a) && a.routes.length));
  els.problems.hidden = !now.length;
  els.problemList.replaceChildren(
    ...now.map((alert) => {
      const li = el("li");
      const btn = el("button", "problem");
      btn.type = "button";
      btn.dataset.key = `problem-${alert.id}`;
      const lines = el("span", "problem-lines");
      alert.routes.forEach((r) => lines.append(bullet(r)));
      const text = el("span", "problem-text");
      const header = el("span");
      header.append(routeText(alert.header));
      text.append(el("strong", null, alert.types.map(statusWord).join(" · ")), header);
      btn.append(lines, text);
      btn.addEventListener("click", () => selectLine(alert.routes[0]));
      li.append(btn);
      return li;
    }),
  );
}

// ---------- every line ----------

function renderTiles() {
  if (page === "stations") return;
  const issuesOnly = els.issuesOnly.checked;
  const routes = Object.keys(statuses).filter((r) => !issuesOnly || statuses[r].status !== GOOD_SERVICE);
  if (!routes.length && Object.keys(statuses).length) {
    els.tiles.replaceChildren(el("p", "empty", t("allGood")));
    return;
  }
  const tile = (route) => {
    const info = statusOf(route);
    const node = el("button", `tile ${severity(info.status)}`);
    node.type = "button";
    node.dataset.key = `tile-${route}`;
    if (selected && selected.route === route) node.classList.add("selected");
    node.append(bullet(route, "big"));
    if (SHUTTLES.includes(route)) node.append(el("span", "tile-sub", t(`tile.${route}`)));
    node.append(el("span", "tile-status", statusWord(info.status)));
    if (isFavorite(route)) { const saved = el("span", "tile-saved"); saved.append(icon("star")); node.append(saved); }
    node.setAttribute("aria-label", `${longName(route)}: ${statusWord(info.status)}${isFavorite(route) ? t("line.saved") : ""}`);
    node.addEventListener("click", () => selectLine(route));
    return node;
  };
  const groups = TRUNKS.map((trunk) => routes.filter((r) => trunk.includes(r) || trunk.includes(r.replace(/X$/, ""))));
  const grouped = new Set(groups.flat());
  const others = routes.filter((r) => !grouped.has(r));
  if (others.length) groups.push(others);
  els.tiles.replaceChildren(
    ...groups.filter((g) => g.length).map((g) => {
      const trunk = el("div", "trunk");
      trunk.style.setProperty("--trunk", LINE_COLORS[g[0].replace(/X$/, "")] || "#808183");
      trunk.setAttribute("role", "group");
      trunk.setAttribute("aria-label", g.map(shortName).join(" "));
      trunk.append(...g.map(tile));
      return trunk;
    }),
  );
}

// ---------- details panel ----------

function alertItem(alert) {
  const item = el("article", `alert ${severity(alert.type || "Delays")}`);
  const heading = el("h4"); heading.append(icon("triangle-alert"), document.createTextNode(!alert.type ? t("alert.fallbackType") : getLang() === "en" ? alert.type : statusWord(alert.type))); item.append(heading);
  const header = el("p", "alert-header"); header.append(routeText(alert.header)); item.append(header);
  const start = when(alert.start);
  const end = when(alert.end);
  if (start || end) item.append(el("p", "meta", t("alert.window", { start: start || t("alert.now"), end: end || t("alert.furtherNotice") })));
  if (alert.description) {
    const more = el("details");
    const description = el("p", "alert-more"); description.append(routeText(alert.description));
    more.append(el("summary", null, t("alert.moreDetails")), description);
    item.append(more);
  }
  return item;
}

function outageItem(o) { return equipmentReport(o, when); }

function saveButton(route) {
  return saveControl({saved:isFavorite(route), pending:isPending(route), label:"line", key:`save-${route}`, onClick:() => onSave(route)});
}
function linkButton(href, iconName, text, key) {
  const link = el("a", "btn");
  link.href = href;
  link.dataset.key = key;
  link.append(icon(iconName), document.createTextNode(text));
  return link;
}
function scrollToDetails() {
  if (window.matchMedia("(max-width: 1023px)").matches) els.details.scrollIntoView({behavior:window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "instant" : "smooth", block:"start"});
}
function accessibilityCard(station, route) {
  const card = el("section", "accessibility-card");
  const heading = el("h3"); heading.append(icon("accessibility"), document.createTextNode(t("access.title"))); card.append(heading);
  if (station) {
    card.append(el("h4", null, t("access.published")), el("p", null, accessibilityText(station.accessibility)));
    if (station.accessibility_notes) card.append(el("p", "meta", station.accessibility_notes));
  } else card.append(el("p", "meta", t("access.lineReports")));
  if (equipmentWarning) card.append(el("p", "data-warning", equipmentWarning));
  const reports = station ? stationOutages(outages, station) : outages.filter((o) => o.lines.includes(route));
  for (const [upcoming, title] of [[false, t("access.current")], [true, t("access.scheduled")]]) {
    const items = reports.filter((o) => Boolean(o.upcoming) === upcoming);
    card.append(el("h4", null, title), ...(items.length ? items.map(outageItem) : [el("p", "empty", t("access.none"))]));
  }
  card.append(el("p", "meta", t("access.disclaimer")));
  return card;
}
function renderDetails() {
  if (!selected) return;
  if (selected.station) return renderStationDetails();
  const {route, alerts, warning} = selected;
  const info = statusOf(route);
  const head = el("section", "line-summary");
  head.append(bullet(route,"huge"), el("h2",null,longName(route)), el("p",`details-status ${severity(info.status)}`,statusWord(info.status)));
  const actions = el("div","detail-actions");
  if (authOn) actions.append(saveButton(route));
  actions.append(linkButton(`/map/?line=${encodeURIComponent(route.replace(/X$/, ""))}`, "map", t("details.onMap"), `map-${route}`));
  head.append(actions);
  const body = [];
  const overview = el("div","detail-overview"); overview.append(head,accessibilityCard(null,route)); body.push(overview);
  if (warning) body.push(el("p","data-warning",warning));
  if (!alerts) body.push(el("p","empty",selected.error ? t("alertsUnavailable") : t("loadingAlerts")));
  else body.push(alertColumns(alerts,`line-${route}`));
  if (selected.stops) body.push(allStops(route, selected.stops));
  els.details.replaceChildren(...body);
}

// Every stop on the line, north end first, with branches after the main line.
function allStops(route, data) {
  const box = el("details", "line-stops-detail");
  const count = data.stops.length + data.branches.reduce((n, b) => n + b.stops.length, 0);
  box.open = stopsOpen.has(route);
  box.addEventListener("toggle", () => { if (box.open) stopsOpen.add(route); else stopsOpen.delete(route); });
  box.append(el("summary", null, t("line.allStops", { n: count })));
  box.append(el("p", "meta", t("line.between", { a: data.south, b: data.north })));
  const list = (stops) => {
    const ol = el("ol", "line-stop-list");
    ol.style.setProperty("--line", LINE_COLORS[route] || "#808183");
    [...stops].reverse().forEach((stop) => {
      const li = el("li");
      const link = el("a", "line-stop");
      link.href = `/station/${encodeURIComponent(stop.id)}/`;
      link.append(el("span", "line-stop-name", stop.name));
      const others = el("span", "station-lines");
      stop.lines.filter((r) => r !== route).forEach((r) => others.append(bullet(r, "small")));
      link.append(others);
      li.append(link);
      ol.append(li);
    });
    return ol;
  };
  box.append(list(data.stops));
  data.branches.forEach((b) => box.append(el("h3", "branch-title", t("line.branch", { place: b.toward })), list(b.stops)));
  return box;
}

async function loadLineStops(route) {
  const key = route.replace(/X$/, "");
  try {
    const data = lineStopsCache.get(key) || await getJSON(`/api/line/${encodeURIComponent(key)}/`);
    lineStopsCache.set(key, data);
    if (selected?.route === route) { selected.stops = data; keepFocus(renderDetails); }
  } catch (_) { /* no stop list for this line */ }
}

// ---------- your commute (saved on the map's directions) ----------

async function renderCommute() {
  const saved = loadCommute();
  const box = document.getElementById("commute");
  if (!box) return;
  box.hidden = !saved;
  if (!saved) return;
  document.getElementById("commute-route").textContent = `${saved.from.name} → ${saved.to.name}`;
  const body = document.getElementById("commute-body");
  if (!commutePlan) body.replaceChildren(el("p", "meta", t("trip.finding")));
  try {
    const plan = await planTrip({ from: saved.from.id, to: saved.to.id });
    const option = plan.options[0];
    if (!option) { body.replaceChildren(el("p", "meta", t("trip.none"))); return; }
    const leg = firstRide(option);
    let departures = [];
    try { if (leg) departures = departuresFor(leg, await getArrivals(leg.from.id)); } catch (_) {}
    commutePlan = { plan, option, departures };
  } catch (err) {
    if (!commutePlan) { body.replaceChildren(el("p", "meta", t("trip.failed", { error: err.message }))); return; }
  }
  const { plan, option, departures } = commutePlan;
  body.replaceChildren(optionCard(option, {
    statuses, alerts: activeAlerts, departures, fare: plan.fare,
    onOpen: () => { window.location.href = `/map/?from=${encodeURIComponent(saved.from.id)}&to=${encodeURIComponent(saved.to.id)}`; },
  }));
}
function alertColumns(alerts,key) {
  const columns = el("div","alert-columns");
  columns.append(alertPreview(t("happeningNow"),alerts.filter((a)=>a.active),`${key}-now`,alertItem,t("noCurrentAlerts")),alertPreview(t("comingUp"),alerts.filter((a)=>!a.active),`${key}-upcoming`,alertItem,t("noUpcomingAlerts")));
  return columns;
}

async function loadLineAlerts(route) {
  try {
    const data = await getJSON(`${ALERTS_URL}?route=${encodeURIComponent(route)}`);
    if (selected && selected.route === route) {
      selected.alerts = data.alerts;
      selected.warning = data.warning || "";
      selected.error = false;
      keepFocus(renderDetails);
    }
  } catch (err) {
    if (selected?.route === route) {
      selected.warning = t("warn.alertsFailed", { error: err.message });
      selected.error = true;
      keepFocus(renderDetails);
    }
  }
}

function selectLine(route) {
  selected = { route, alerts: null, stops: lineStopsCache.get(route.replace(/X$/, "")) || null };
  renderTiles();
  renderDetails();
  loadLineAlerts(route);
  if (!selected.stops) loadLineStops(route);
  scrollToDetails();
}

// ---------- saving lines + alerts when they change ----------

function onSave(route) {
  if (!user) {
    saveAfterSignIn = route;
    signIn()
      .then((ok) => { if (!ok) saveAfterSignIn = null; })
      .catch((err) => { saveAfterSignIn = null; toast(err.message); });
    return;
  }
  toggleFavorite(route).catch((err) => toast(t("toast.saveFailed", { error: err.message })));
}

function notifyOn() {
  try { return localStorage.getItem(NOTIFY_KEY) === "1"; } catch (_) { return false; }
}

function setNotify(on) {
  try { localStorage.setItem(NOTIFY_KEY, on ? "1" : "0"); } catch (_) {}
  renderMine();
}

async function onNotifyClick() {
  els.notify.disabled = true;
  try {
    if (notifyOn()) {
      await disablePush().catch(() => {});
      setNotify(false);
      toast(t("toast.notifyOff"));
      return;
    }
    // Best: real push alerts that arrive even when this tab is closed.
    const support = await pushSupport();
    if (support === "ok") {
      try {
        await enablePush(getLang());
        setNotify(true);
        toast(t("toast.pushOn"));
        return;
      } catch (err) {
        if (err.name === "NotAllowedError") { toast(t("toast.notifyBlocked")); return; }
        toast(t("toast.pushFailed", { error: err.message }));
      }
    } else if (support === "ios-install") {
      toast(t("toast.iosInstall"));
    }
    // Fallback: alerts while this page is open.
    if ("Notification" in window && Notification.permission !== "granted") {
      const answer = await Notification.requestPermission();
      if (answer !== "granted") toast(t("toast.notifyBlocked"));
    }
    setNotify(true);
    if (support !== "ios-install") toast(t("toast.notifyOn"));
  } finally {
    els.notify.disabled = false;
  }
}

function announceChanges() {
  const before = lastStatuses;
  lastStatuses = Object.fromEntries(Object.entries(statuses).map(([r, s]) => [r, s.status]));
  if (!before || !user) return;
  const changed = favoriteRoutes().filter((r) => before[r] && lastStatuses[r] && before[r] !== lastStatuses[r]);
  if (!changed.length) return;
  const message = changed.map((r) => `${longName(r)}: ${statusWord(lastStatuses[r])}`).join(" · ");
  toast(message);
  if (notifyOn() && "Notification" in window && Notification.permission === "granted") {
    new Notification(t("toast.linesChanged"), { body: message });
  }
}

// ---------- loading + account ----------

function renderAll() {
  keepFocus(() => {
    renderHeadline();
    renderSummary();
    renderMine();
    renderSavedStations();
    renderProblems();
    renderTiles();
    renderDetails();
  });
}

async function loadEverything() {
  els.refresh.disabled = true;
  try {
    // Status first: that request is the one that refreshes from the MTA, so the
    // alerts request right after it reads fresh data instead of racing it.
    const status = await getJSON(STATUS_URL);
    const [alerts, elevators] = await Promise.all([
      getJSON(`${ALERTS_URL}?active=1`),
      getJSON(ELEVATORS_URL).catch(() => ({ outages, warning: t("warn.elevatorsUnavailable") })),
    ]);
    statuses = status.routes || {};
    activeAlerts = alerts.alerts || [];
    outages = elevators.outages || [];
    equipmentWarning = elevators.warning || "";
    const warning = status.warning || elevators.warning;
    els.warning.hidden = !warning;
    els.warning.textContent = warning || "";
    lastUpdated = new Date();
    renderUpdated();
    announceChanges();
    renderAll();
    renderCommute();
    if (selected?.station) loadStationAlerts(selected.station);
    else if (selected) loadLineAlerts(selected.route);
  } catch (err) {
    els.warning.hidden = false;
    els.warning.textContent = t("warn.statusFailed", { error: err.message });
  } finally {
    els.refresh.disabled = false;
    markReady();
  }
}

async function onUserChange(newUser) {
  const current = ++authGeneration;
  authOn = true; // Firebase loaded, so saving lines is possible
  user = newUser;
  els.account.hidden = false;
  els.signInBtn.hidden = Boolean(user);
  els.me.hidden = !user;
  if (user) {
    els.meName.textContent = user.name;
    els.meAvatar.textContent = user.name.charAt(0).toUpperCase();
    els.meAvatar.style.backgroundImage = user.photo ? `url("${encodeURI(user.photo)}")` : "";
  }
  try {
    await loadFavorites(Boolean(user));
  } catch (err) {
    toast(t("toast.loadSavedFailed", { error: err.message }));
  }
  if (current !== authGeneration) return;
  if (user && saveAfterSignIn) {
    const target = saveAfterSignIn;
    if (typeof target === "object") { if (!isStationSaved(target.id)) onSaveStation(target); }
    else if (!isFavorite(target)) onSave(target);
  }
  saveAfterSignIn = null;
  renderAll();
}

// ---------- language (Task 7) ----------

function renderUpdated() {
  if (!lastUpdated) return;
  els.updated.textContent = t("updated", { time: lastUpdated.toLocaleTimeString(locale(), { hour: "numeric", minute: "2-digit" }) });
}

// Select the option with this value (works in every browser and in the test DOM).
function selectOption(select, value) {
  select.querySelectorAll("option").forEach((o) => { o.selected = o.value === value; });
}

function fillLineFilter() {
  const select = $("station-line");
  const chosen = select.value;
  const routes = [...new Set(stations.flatMap((s) => s.lines))].sort();
  select.replaceChildren(new Option(t("station.allLines"), ""), ...routes.map((r) => new Option(longName(r), r)));
  if (chosen) selectOption(select, chosen); // keep the chosen line after rebuilding in a new language
}

function applyLanguage() {
  applyStaticText();
  document.title = `${t(page === "stations" ? "page.stations" : "page.lines")} · NYC Transit Hub`;
  const picker = $("lang");
  if (picker) selectOption(picker, getLang());
  renderUpdated();
  if (catalogReady) { fillLineFilter(); renderStationSearch(); }
  renderAll();
  renderCommute();
  if (notifyOn()) updatePushLanguage(getLang());
}

// ---------- start ----------

try { els.issuesOnly.checked = localStorage.getItem(ISSUES_ONLY_KEY) === "1"; } catch (_) {}
els.issuesOnly.addEventListener("change", () => {
  try { localStorage.setItem(ISSUES_ONLY_KEY, els.issuesOnly.checked ? "1" : "0"); } catch (_) {}
  keepFocus(renderTiles);
});
els.refresh.prepend(icon("refresh-cw"));
// Read the headline and the counts aloud (the speaker button under the headline).
document.getElementById("summary")?.after(readAloudButton(() => `${spokenText(document.getElementById("headline"))}. ${spokenText(document.getElementById("summary"))}`, "btn small headline-read"));
els.refresh.addEventListener("click", loadEverything);
els.notify.addEventListener("click", onNotifyClick);
els.signInBtn.addEventListener("click", () => signIn().catch((err) => toast(err.message)));
els.signOutBtn?.addEventListener("click", () => signOut());
onFavoritesChange(renderAll);
$("lang")?.addEventListener("change", (event) => { setLang(event.target.value); applyLanguage(); });
if (getLang() !== "en") applyLanguage();

loadEverything();
setInterval(loadEverything, REFRESH_MS);
registerServiceWorker();
startAuth(onUserChange); // sign-in is optional: everything above works without it

// ---------- station browsing ----------
function stationRow(station, keyPrefix) {
  const button = el("button", "station-result");
  button.type = "button";
  button.dataset.key = `${keyPrefix}-${station.id}`;
  button.append(el("strong", null, station.name), el("span", "meta", station.borough));
  const lines = el("span", "station-lines");
  station.lines.forEach((r) => lines.append(bullet(r)));
  button.append(lines);
  button.addEventListener("click", () => selectStation(station));
  return button;
}
function renderStationSearch() {
  const results = searchStations(stations, $("station-query").value, $("station-line").value);
  $("station-message").textContent = results.length ? `${tn("station.count", results.length)}${results.length > 20 ? t("station.showing20") : ""}` : t("station.none");
  $("station-results").replaceChildren(...results.slice(0, 20).map((s) => stationRow(s, "search")));
}
async function loadStations() {
  $("station-retry").hidden = true;
  $("station-message").textContent = t("station.loading");
  try {
    const data = await getJSON("/api/stations/");
    stations = data.stations;
    catalogReady = true;
    fillLineFilter();
    renderStationSearch();
    renderSavedStations();
  } catch (err) {
    $("station-message").textContent = t("station.loadFailed", { error: err.message });
    $("station-retry").hidden = false;
  }
}
function renderSavedStations() {
  $("saved-stations").hidden = page !== "stations" || !user;
  const rows = savedStations().map((favorite) => {
    const station = stations.find((s) => s.id === favorite.station_id);
    const row = el("div", "saved-station-row");
    row.append(station ? stationRow(station, "saved") : el("span", null, favorite.name));
    const remove = el("button", "text-btn", t("remove"));
    remove.type = "button";
    remove.dataset.key = `remove-station-${favorite.id}`;
    remove.setAttribute("aria-label", t("removeStation", { name: favorite.name }));
    remove.disabled = stationPending(favorite.station_id || favorite.id);
    remove.addEventListener("click", () => toggleStation(favorite.station_id, favorite.id).catch((err) => toast(err.message)));
    row.append(remove);
    return row;
  });
  $("saved-station-list").replaceChildren(...(rows.length ? rows : [el("p", "empty", t("stationsEmpty"))]));
}
function onSaveStation(station) {
  if (!user) {
    saveAfterSignIn = station;
    signIn().then((ok) => { if (!ok) saveAfterSignIn = null; }).catch((err) => { saveAfterSignIn = null; toast(err.message); });
    return;
  }
  toggleStation(station.id).catch((err) => toast(t("toast.stationSaveFailed", { error: err.message })));
}
function stationOverview(station) {
  const head = el("section", "station-detail-head");
  head.append(el("h2", null, station.name), el("p", "meta", station.borough));
  const lines = el("div", "station-lines");
  station.lines.forEach((r) => { const link = el("a", "text-btn line-link"); link.href=`/lines/?route=${encodeURIComponent(r)}`; link.dataset.key=`station-line-${r}`; link.append(bullet(r)); link.setAttribute("aria-label",t("station.viewLine",{name:longName(r)})); lines.append(link); });
  head.append(lines);
  const actions = el("div","detail-actions");
  if (authOn) actions.append(saveControl({saved:isStationSaved(station.id),pending:stationPending(station.id),label:"station",key:`save-station-${station.id}`,onClick:()=>onSaveStation(station)}));
  actions.append(linkButton(`/station/${encodeURIComponent(station.id)}/`, "chevron-right", t("details.stationPage"), `station-page-${station.id}`));
  head.append(actions);
  return head;
}
function renderStationDetails() {
  const {station,alerts,warning} = selected;
  const overview = el("div","detail-overview"); overview.append(stationOverview(station),accessibilityCard(station));
  const body = [overview,el("h3",null,t("station.alertsTitle")),el("p","meta",t("station.alertsNote"))];
  if (warning) body.push(el("p","data-warning",warning));
  if (!alerts) body.push(el("p","empty",selected.error ? t("alertsUnavailable") : t("loadingAlerts")));
  else body.push(alertColumns(alerts,`station-${station.id}`));
  els.details.replaceChildren(...body);
}
async function loadStationAlerts(station) {
  const target = selected;
  try {
    const data = await getJSON(ALERTS_URL);
    if (selected !== target) return;
    selected.alerts = stationAlerts(data.alerts, station);
    selected.warning = data.warning || "";
    selected.error = false;
  } catch (err) {
    if (selected !== target) return;
    selected.warning = `${t("warn.alertsFailed", { error: err.message })} ${selected.alerts ? "" : t("alertsUnavailable")}`.trim();
    selected.error = true;
  }
  keepFocus(renderDetails);
}
function selectStation(station) {
  selected = { station, alerts: null, warning: "" };
  renderTiles(); renderDetails(); loadStationAlerts(station);
  scrollToDetails();
}
$("station-query").addEventListener("input", () => { if (catalogReady) renderStationSearch(); });
$("station-line").addEventListener("change", () => { if (catalogReady) renderStationSearch(); });
$("station-retry").addEventListener("click", loadStations);
if (page === "stations") loadStations();

const initialRoute = new URLSearchParams(window.location.search).get("route");
if (page === "lines" && (Object.hasOwn(LINE_COLORS, initialRoute) || ["6X", "7X"].includes(initialRoute))) selectLine(initialRoute);
