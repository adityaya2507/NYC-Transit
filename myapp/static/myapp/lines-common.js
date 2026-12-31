// Shared by the Lines pages (lines.js, line-page.js, planned.js): status helpers, trunk
// names, and their extra text (merged into the site's dictionary on import).

import "./i18n-lines.js";
import { t, tStatus } from "./i18n.js";
import { nyClockText, nyDateText, nyDayKey } from "./ny-time.js";

export const GOOD_SERVICE = "Good Service";
export const INFO_ONLY_TYPES = ["Station Notice"];

// Grouped by trunk like the MTA's own boards; the trunk name is what riders call the route.
export const TRUNKS = [
  { name: "trunk.broadway7", lines: ["1", "2", "3"] },
  { name: "trunk.lex", lines: ["4", "5", "6"] },
  { name: "trunk.flushing", lines: ["7"] },
  { name: "trunk.8av", lines: ["A", "C", "E"] },
  { name: "trunk.6av", lines: ["B", "D", "F", "M"] },
  { name: "trunk.crosstown", lines: ["G"] },
  { name: "trunk.nassau", lines: ["J", "Z"] },
  { name: "trunk.canarsie", lines: ["L"] },
  { name: "trunk.broadway", lines: ["N", "Q", "R", "W"] },
  { name: "trunk.shuttles", lines: ["GS", "FS", "H"] },
  { name: "trunk.sir", lines: ["SI"] },
];
export const trunkOf = (route) => TRUNKS.find((g) => g.lines.includes(route));

/** "good" | "suspended" | "delays" (any other unplanned problem) | "planned" | "info" */
export function category(status = GOOD_SERVICE) {
  if (!status || status === GOOD_SERVICE) return "good";
  if (INFO_ONLY_TYPES.includes(status)) return "info";
  const s = status.toLowerCase();
  if (status.startsWith("Planned")) return "planned";
  if (s.includes("suspend") || s.includes("no trains")) return "suspended";
  return "delays";
}

export const severityClass = (cat) => ({ good: "good", planned: "planned", info: "good" }[cat] || "bad");

export function statusLabel(status = GOOD_SERVICE) {
  const cat = category(status);
  if (cat === "planned") return tStatus("Planned work");
  return tStatus(status.charAt(0) + status.slice(1).toLowerCase());
}

export function relTime(iso, locale) {
  const diff = (new Date(iso).getTime() - Date.now()) / 1000;
  const fmt = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  const abs = Math.abs(diff);
  if (abs < 60) return fmt.format(Math.round(diff), "second");
  if (abs < 3600) return fmt.format(Math.round(diff / 60), "minute");
  if (abs < 86400) return fmt.format(Math.round(diff / 3600), "hour");
  return fmt.format(Math.round(diff / 86400), "day");
}

export function range(startIso, endIso, locale) {
  const s = new Date(startIso);
  const e = new Date(endIso);
  const sameDay = nyDayKey(s) === nyDayKey(e);
  const day = { weekday: "short", month: "short", day: "numeric" };
  const hour = { hour: "numeric", minute: "2-digit" };
  if (sameDay) return `${nyDateText(s, locale, day)}, ${nyClockText(s, locale, hour)} – ${nyClockText(e, locale, hour)}`;
  return `${nyDateText(s, locale, day)} ${nyClockText(s, locale, hour)} – ${nyDateText(e, locale, day)} ${nyClockText(e, locale, hour)}`;
}

export const kindLabel = (kind) => t(`kind.${kind}`);
