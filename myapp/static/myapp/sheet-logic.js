// Pure bottom-sheet gesture math, drag state machine, core-map bounds filter,
// and live-train filter counting for map.js (kept DOM-free for unit tests).

export const SHEET_PEEK_PX = 150;
export const SHEET_STOPS = [0.48, 0.9];
export const SHEET_FLICK_PX_MS = 0.45;
export const SHEET_TAP_SLOP_PX = 4;

const OPTIONAL_RAIL_KINDS = new Set([
  "lirr",
  "mnr",
  "metro-north",
  "metronorth",
  "njt",
  "path",
  "ferry",
  "airtrain",
  "commuter",
]);

/** Compute dynamic peek height so wrapped titles/search rows never clip. */
export function computeSheetPeekPx(handleH = 0, headH = 0, minPeek = SHEET_PEEK_PX) {
  return Math.max(minPeek, Math.ceil((handleH || 0) + (headH || 0) + 10));
}

/** Return [peek, half, full] detent heights in pixels for a viewport height. */
export function computeSheetStops(maxH, peekPx = SHEET_PEEK_PX, fractions = SHEET_STOPS) {
  const peek = Math.min(peekPx, maxH * fractions[0]);
  return [peek, ...fractions.map((f) => f * maxH)];
}

/** Clamp a desired sheet height between peek and the highest detent. */
export function clampSheetHeight(px, maxH, peekPx = SHEET_PEEK_PX, fractions = SHEET_STOPS) {
  const stops = computeSheetStops(maxH, peekPx, fractions);
  return Math.max(stops[0], Math.min(px, stops[stops.length - 1]));
}

/** Snap to the nearest detent, or advance one detent when velocity crosses flick threshold. */
export function chooseSnapStop(px, stops, velocityY = 0, flickThreshold = SHEET_FLICK_PX_MS) {
  if (!stops.length) return px;
  if (Math.abs(velocityY) >= flickThreshold) {
    // Negative Y velocity means pointer moved upward (expanding the sheet).
    const expanding = velocityY < 0;
    return expanding
      ? stops.find((s) => s > px + 16) ?? stops[stops.length - 1]
      : [...stops].reverse().find((s) => s < px - 16) ?? stops[0];
  }
  return stops.reduce((best, s) => (Math.abs(s - px) < Math.abs(best - px) ? s : best), stops[0]);
}

/** Step one detent up or down for ArrowUp / ArrowDown on the sheet handle. */
export function nextKeyboardStop(currentPx, stops, key) {
  const step = key === "ArrowUp" ? 1 : key === "ArrowDown" ? -1 : 0;
  if (!step || !stops.length) return null;
  const index = stops.reduce((bi, s, i) => (Math.abs(s - currentPx) < Math.abs(stops[bi] - currentPx) ? i : bi), 0);
  return stops[Math.max(0, Math.min(stops.length - 1, index + step))];
}

/**
 * Pure pointer drag state machine guarding pointerId ownership (multi-touch safety),
 * flick velocity estimation, pointercancel rollback, and tap-to-cycle behavior.
 */
export function createSheetDragState() {
  let active = null; // { target, pointerId, startY, startH, lastY, lastT, velocityY, moved, height }

  return {
    isDragging: () => active !== null,
    activePointerId: () => (active ? active.pointerId : null),

    down({ target, pointerId, clientY, timeStamp = 0, startHeight }) {
      // Ignore secondary touches/pointers while a drag is already active.
      if (active !== null) return false;
      active = {
        target,
        pointerId,
        startY: clientY,
        startH: startHeight,
        lastY: clientY,
        lastT: timeStamp,
        velocityY: 0,
        moved: false,
        height: startHeight,
      };
      return true;
    },

    move({ target, pointerId, clientY, timeStamp = 0 }) {
      if (!active || active.target !== target || active.pointerId !== pointerId) return null;
      const dt = Math.max(1, timeStamp - active.lastT);
      active.velocityY = (clientY - active.lastY) / dt;
      active.lastY = clientY;
      active.lastT = timeStamp;
      if (Math.abs(clientY - active.startY) > SHEET_TAP_SLOP_PX) active.moved = true;
      active.height = active.startH + (active.startY - clientY);
      return active.height;
    },

    up({ target, pointerId, stops, isHandle = false }) {
      if (!active || active.target !== target || active.pointerId !== pointerId) return null;
      const finished = active;
      active = null;
      if (finished.moved) {
        return { kind: "snap", targetPx: chooseSnapStop(finished.height, stops, finished.velocityY), velocityY: finished.velocityY };
      }
      if (!isHandle) return { kind: "ignore" };
      const next = stops.find((s) => s > finished.startH + 10) ?? stops[0];
      return { kind: "cycle", targetPx: next };
    },

    cancel({ target, pointerId, stops }) {
      if (!active || active.target !== target || active.pointerId !== pointerId) return null;
      const finished = active;
      active = null;
      // On OS/browser pointercancel, settle neutrally without applying flick inertia.
      return { kind: "cancel", targetPx: chooseSnapStop(finished.height, stops, 0) };
    },
  };
}

/** True when a station belongs to the core four-borough subway network. */
export function isCoreCityStation(station) {
  if (!station) return false;
  const kind = String(station.kind || "").toLowerCase();
  const mode = String(station.mode || "").toLowerCase();
  if (OPTIONAL_RAIL_KINDS.has(kind) || OPTIONAL_RAIL_KINDS.has(mode)) return false;
  if (station.optional_rail === true) return false;
  if (Array.isArray(station.lines) && station.lines.length > 0 && station.lines.every((l) => l === "SI")) return false;
  return true;
}

/** Count currently visible trains based on an active filter predicate. */
export function countVisibleTrains(trains, isVisible, ok = true, fallbackCount = 0) {
  if (!ok) return 0;
  if (Array.isArray(trains) && trains.length > 0) {
    return trains.filter((tr) => isVisible(tr.route)).length;
  }
  return fallbackCount;
}

/** Expand mobile bottom sheet for map search only when results exist and the rider hasn't collapsed it for this query. */
export function shouldExpandSheetForSearch({ query, resultCount, sheetHeight, targetHeight, collapsedQuery = null }) {
  const q = String(query || "").trim();
  if (!q || resultCount <= 0) return false;
  if (collapsedQuery && collapsedQuery === q) return false;
  return sheetHeight < targetHeight;
}
