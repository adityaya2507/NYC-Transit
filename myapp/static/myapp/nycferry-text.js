// NYC Ferry popup text (IN-06 stage 3), kept apart from Leaflet so it can be tested on its own.
import { t } from "./i18n.js";
import "./i18n-nav.js";

/** A landing's popup lines: its next boats from the published timetable (never live; nothing shown from
 *  a timetable that doesn't cover today). */
export function nycFerryPopup(landing, data, clock) {
  const lines = [landing.name, landing.accessible ? t("nycferry.stepFree") : t("nycferry.stepFreeUnknown")];
  if (!data.covers_today) lines.push(t("nycferry.noTimetable"));
  else if (!landing.next.length) lines.push(t("nycferry.noneToday"));
  else {
    lines.push(t("nycferry.nextBoats"));
    for (const boat of landing.next) {
      const name = data.routes[boat.route]?.name || boat.route;
      lines.push(t("nycferry.boat", { time: clock(boat.at), route: name, toward: boat.toward }));
    }
  }
  return lines;
}

