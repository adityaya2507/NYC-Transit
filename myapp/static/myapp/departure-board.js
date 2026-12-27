// Pure R28 departure board freshness & timestamp helpers.
// Shared by station-page.js and trip.js (arrivalsBoard).

export const MIN_EPOCH_SEC = 946_684_800; // 2000-01-01T00:00:00Z
export const MAX_EPOCH_SEC = 1e11; // rejects millisecond timestamps (e.g. 1.8e12, 1e15)
export const STALE_ARRIVALS_MS = 120 * 1000;
export const MAX_FUTURE_SKEW_MS = 60 * 1000;

export function isValidEpochSec(sec) {
  return typeof sec === "number" && Number.isFinite(sec) && sec >= MIN_EPOCH_SEC && sec < MAX_EPOCH_SEC;
}

/**
 * Classify departure board freshness without treating missing/skewed timestamps,
 * response-assembly time alone, partial responses, or cached/stale responses as live.
 * @param {object|null} data
 * @param {number} [nowMs]
 * @returns {"live"|"scheduled"|"stale"|"partial"|"unknown"|"unavailable"}
 */
export function describeDepartureFreshness(data, nowMs = Date.now()) {
  if (!data || data.available === false) return "unavailable";
  if (data._fromCache === true || Boolean(data.saved_at) || data.stale === true) return "stale";
  if (data.live === false || data.scheduled === true) return "scheduled";

  const hasSourceTs = isValidEpochSec(data.source_updated);
  const ts = hasSourceTs ? data.source_updated : isValidEpochSec(data.updated) ? data.updated : null;
  if (ts !== null) {
    const ageMs = nowMs - ts * 1000;
    if (ageMs > STALE_ARRIVALS_MS) return "stale";
    if (ageMs < -MAX_FUTURE_SKEW_MS) return "unknown";
  }

  if (data.complete === false) return "partial";
  if (ts !== null && (data.live === true || hasSourceTs)) return "live";
  return "unknown";
}

/** Format an epoch-seconds timestamp safely; returns "" when missing, implausible, or Invalid Date. */
export function formatUpdatedTime(updatedSec, loc = "en-US") {
  if (!isValidEpochSec(updatedSec)) return "";
  try {
    const d = new Date(updatedSec * 1000);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleTimeString(loc, {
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
  const rawTs = isValidEpochSec(data?.source_updated) ? data.source_updated : data?.updated;
  const skewedFuture = isValidEpochSec(rawTs) && nowMs - rawTs * 1000 < -MAX_FUTURE_SKEW_MS;
  const time = skewedFuture ? "" : formatUpdatedTime(rawTs, loc);
  if (state === "unavailable") return { state, text: t("arrivals.unavailable") };
  if (state === "stale") {
    return { state, text: time ? `${t("freshness.stale")} · ${time}` : t("freshness.stale") };
  }
  if (state === "scheduled") {
    return { state, text: time ? `${t("preview.scheduled")} · ${time}` : t("preview.scheduled") };
  }
  if (state === "partial") {
    return { state, text: time ? `${t("arrivals.partial")} · ${time}` : t("arrivals.partial") };
  }
  if (state === "live") {
    return { state, text: time ? t("station.liveAt", { time }) : t("preview.live") };
  }
  return { state, text: time ? t("arrivals.updatedAt", { time }) : t("arrivals.updated") };
}
