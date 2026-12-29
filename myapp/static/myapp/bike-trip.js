// Citi Bike door to door (IN-09 stage 2): one card under the trip options, from /api/bike-trip/.
// Dock counts are live from Citi Bike and say how old they are; the ride time is an estimate and says so.
import { el, icon } from "./components.js";
import { t } from "./i18n.js";
import "./i18n-nav.js";

/** Whether a Citi Bike suggestion belongs on this search: only for trips leaving now (live counts), and never on a
 * step-free search. A docked bike is no step-free way to travel, and we know nothing about adaptive bikes at a dock
 * (Account 3 on #45). */
export const bikeOffered = ({ mode, stepFree } = {}) => mode === "now" && !stepFree;

/** The card's lines as text (no DOM), so they can be tested on their own. */
export function bikeLines(trip, tr = t) {
  if (!trip?.ok) return null;
  const [walkTo, ride, walkFrom] = trip.legs;
  const start = trip.start_dock;
  const end = trip.end_dock;
  const lines = [
    tr("bike.summary", { minutes: trip.minutes, walkTo: walkTo.minutes, ride: ride.minutes, walkFrom: walkFrom.minutes }),
    Number.isFinite(start.ebikes)
      ? tr("bike.startDockE", { bikes: start.bikes, ebikes: start.ebikes, dock: start.name })
      : tr("bike.startDock", { bikes: start.bikes, dock: start.name }),
    tr("bike.endDock", { docks: end.docks, dock: end.name }),
    tr("bike.updated", { minutes: Math.max(1, Math.round(Math.max(start.age_seconds, end.age_seconds) / 60)) }),
  ];
  // Only e-bikes left: the classic single-ride price would be wrong, so don't show it (Account 3 on #45).
  if (trip.price.ebike_only) lines.push(tr("bike.ebikeOnly"));
  else {
    lines.push(tr("bike.price", { fare: `$${trip.price.single_ride.toFixed(2)}`, minutes: trip.price.includes_minutes }));
    if (trip.price.ebikes_here) lines.push(tr("bike.ebikeNote"));
  }
  if (!trip.price.ebike_only && trip.price.over_minutes > 0) {
    lines.push(tr("bike.over", { minutes: trip.price.over_minutes, rate: `$${trip.price.overage_per_min.toFixed(2)}` }));
  }
  lines.push(tr("bike.estimate"));
  return lines;
}

export async function fetchBikeTrip(from, to, { timeout = 6000 } = {}) {
  if (![from?.lat, from?.lon, to?.lat, to?.lon].every(Number.isFinite)) return null;
  const query = new URLSearchParams({ from_lat: from.lat, from_lon: from.lon, to_lat: to.lat, to_lon: to.lon });
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeout);
  try {
    const response = await fetch(`/api/bike-trip/?${query}`, { signal: controller.signal });
    return response.ok ? await response.json() : null;
  } catch {
    return null; // a bike suggestion is a bonus: no card, no error
  } finally {
    clearTimeout(timer);
  }
}

export function bikeCard(trip) {
  const lines = bikeLines(trip);
  if (!lines) return null;
  const card = el("article", "trip-option alt-option bike-option");
  const head = el("p", "trip-option-head");
  head.append(icon("route"), el("strong", null, t("bike.title")));
  card.append(head, ...lines.map((line, i) => el("p", i === 0 ? "trip-when-line" : "meta", line)));
  const credit = el("a", "meta source-credit", trip.attribution);
  credit.href = trip.license_url;
  credit.target = "_blank";
  credit.rel = "noopener";
  card.append(credit);
  return card;
}
