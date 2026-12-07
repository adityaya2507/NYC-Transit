// Pure helpers for the map and station pages (no DOM), so they're easy to test.

export const GOOD_SERVICE = "Good Service";
// Informational alerts never count as problems. Keep in sync with INFO_ONLY_TYPES in mta.py.
export const INFO_ONLY_TYPES = ["Station Notice"];
const EARTH_RADIUS_KM = 6371;
const WALK_METERS_PER_MINUTE = 80; // an easy city walking pace
const RANK = { good: 0, info: 0, planned: 1, bad: 2 };

/** "good" | "planned" | "bad" | "info" for an MTA status word. */
export function severity(status) {
  if (!status || status === GOOD_SERVICE) return "good";
  if (INFO_ONLY_TYPES.includes(status)) return "info";
  return status.startsWith("Planned") ? "planned" : "bad";
}

/** The worst of several severities ("good" when there are none). */
export function worst(severities) {
  return severities.reduce((a, b) => (RANK[b] > RANK[a] ? b : a), "good");
}

/** How a station is doing: the worst status among the lines that stop there. */
export function stationSeverity(station, statuses) {
  return worst(station.lines.map((r) => severity(statuses[r]?.status)));
}

export function distanceKm(a, b) {
  const rad = (d) => (d * Math.PI) / 180;
  const h = Math.sin(rad(b.lat - a.lat) / 2) ** 2
    + Math.cos(rad(a.lat)) * Math.cos(rad(b.lat)) * Math.sin(rad(b.lon - a.lon) / 2) ** 2;
  return 2 * EARTH_RADIUS_KM * Math.asin(Math.sqrt(h));
}

/** The `count` stations closest to `point`, each with its distance, skipping `exceptId`. */
export function nearest(stations, point, count = 5, exceptId = null) {
  return stations
    .filter((s) => s.id !== exceptId && Number.isFinite(s.lat))
    .map((s) => ({ station: s, km: distanceKm(point, s) }))
    .sort((a, b) => a.km - b.km)
    .slice(0, count);
}

export const walkMinutes = (km) => Math.max(1, Math.round((km * 1000) / WALK_METERS_PER_MINUTE));

/** Elevators out of service right now at this station (same matching rules as stations.js). */
export function elevatorsOutAt(station, outages) {
  return outages.filter((o) => !o.upcoming && o.type === "Elevator"
    && (station.outage_names || [station.name]).includes(o.station)
    && o.lines.some((r) => station.lines.includes(r))).length;
}
