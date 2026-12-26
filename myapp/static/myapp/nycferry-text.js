// NYC Ferry popup text (IN-06 stage 3), kept apart from Leaflet so it can be tested on its own.
import { t } from "./i18n.js";
import "./i18n-nav.js";

/** Boat times older than this (seconds since the map fetched them) aren't shown. The layer refreshes
 *  every minute while it's on, so this only bites when refreshes fail. */
export const NYC_FERRY_MAX_AGE = 300;
/** How many boats the server sends per landing (nycferry.NEXT_PER_LANDING). */
export const NYC_FERRY_PER_LANDING = 3;

/** A landing's popup lines: its next boats from the published timetable (never live; nothing shown from
 *  a timetable that doesn't cover today, from a failed or out-of-date fetch, or once a boat has left).
 *  `data.fetched_at` is when the map started the request and `data.failed` marks a failed refresh (both set by
 *  the layer); `now` is epoch seconds. */
export function nycFerryPopup(landing, data, clock, now = Date.now() / 1000) {
  const lines = [landing.name, landing.accessible ? t("nycferry.stepFree") : t("nycferry.stepFreeUnknown")];
  const fresh = !data.failed && data.fetched_at != null && now - data.fetched_at <= NYC_FERRY_MAX_AGE;
  const all = landing.next || [];
  const ahead = all.filter((boat) => boat.at > now);
  if (!fresh) lines.push(t("nycferry.timesExpired"));
  else if (!data.covers_today) lines.push(t("nycferry.noTimetable"));
  else if (ahead.length) {
    lines.push(t("nycferry.nextBoats"));
    for (const boat of ahead) {
      const name = data.routes[boat.route]?.name || boat.route;
      lines.push(t("nycferry.boat", { time: clock(boat.at), route: name, toward: boat.toward }));
    }
  }
  // Every boat we were sent has left. Only a short list means there were no more today; a full one was
  // cut off, so later boats may exist and the next refresh will show them.
  else if (all.length >= NYC_FERRY_PER_LANDING) lines.push(t("nycferry.checking"));
  else lines.push(t("nycferry.noneToday"));
  return lines;
}
