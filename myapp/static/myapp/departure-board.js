// Pure R28 departure board freshness & timestamp helpers.
// Shared by station-page.js and trip.js (arrivalsBoard).

export const STALE_ARRIVALS_MS = 120 * 1000;

/**
 * Classify departure board freshness without treating stale, cached, or scheduled
 * responses as live MTA data.
 * @param {object|null} data
 * @param {number} [nowMs]
 * @returns {"live"|"scheduled"|"stale"|"unavailable"}
 */
export function describeDepartureFreshness(data, nowMs = Date.now()) {
  if (!data || data.available === false) return "unavailable";
  if (
    data._fromCache === true ||
    Boolean(data.saved_at) ||
    data.stale === true ||
    (Number.isFinite(data.updated) && nowMs - data.updated * 1000 > STALE_ARRIVALS_MS)
  ) {
    return "stale";
  }
  if (data.live === false || data.scheduled === true) return "scheduled";
  return "live";
}

/** Format an epoch-seconds timestamp safely; returns "" when missing or invalid. */
export function formatUpdatedTime(updatedSec, loc = "en-US") {
  if (!Number.isFinite(updatedSec) || updatedSec <= 0) return "";
  try {
    return new Date(updatedSec * 1000).toLocaleTimeString(loc, {
      hour: "numeric",
      minute: "2-digit",
      second: "2-digit",
    });
  } catch (_) {
    return "";
  }
}

/** Build honest status text & freshness state for a departure board header. */
export function departureStatusText(data, t, loc = "en-US", nowMs = Date.now()) {
  const state = describeDepartureFreshness(data, nowMs);
  const time = formatUpdatedTime(data?.updated, loc);
  if (state === "unavailable") return { state, text: t("arrivals.unavailable") };
  if (state === "stale") {
    return { state, text: time ? `${t("freshness.stale")} · ${time}` : t("freshness.stale") };
  }
  if (state === "scheduled") {
    return { state, text: time ? `${t("preview.scheduled")} · ${time}` : t("preview.scheduled") };
  }
  return { state, text: time ? t("station.liveAt", { time }) : t("preview.live") };
}
