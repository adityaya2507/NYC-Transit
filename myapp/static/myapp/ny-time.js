// All rider-facing clocks, calendars, and trip-time inputs use New York time
// (America/New_York), never the browser or phone's local timezone.

export const NYC_TIME_ZONE = "America/New_York";

const WEEKDAY_NUM = { Sun: 0, Mon: 1, Tue: 2, Wed: 3, Thu: 4, Fri: 5, Sat: 6 };

const NY_PARTS_FMT = new Intl.DateTimeFormat("en-US", {
  timeZone: NYC_TIME_ZONE,
  hourCycle: "h23",
  weekday: "short",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});

const asDate = (value) => (value instanceof Date ? value : new Date(value));
const validDate = (value) => {
  const d = asDate(value);
  return Number.isNaN(d.getTime()) ? null : d;
};

/** New York wall-clock components for a Date or epoch/ISO timestamp. */
export function nyParts(value = new Date()) {
  const d = validDate(value) || new Date();
  const map = {};
  for (const part of NY_PARTS_FMT.formatToParts(d)) {
    if (part.type !== "literal") map[part.type] = part.value;
  }
  const rawHour = Number(map.hour);
  return {
    year: Number(map.year),
    month: Number(map.month),
    day: Number(map.day),
    hour: rawHour === 24 ? 0 : rawHour,
    minute: Number(map.minute),
    second: Number(map.second),
    weekday: WEEKDAY_NUM[map.weekday] ?? d.getUTCDay(),
  };
}

/** YYYY-MM-DD in New York time. */
export function nyDayKey(value = new Date()) {
  const p = nyParts(value);
  return `${p.year}-${String(p.month).padStart(2, "0")}-${String(p.day).padStart(2, "0")}`;
}

/** Add calendar days to a YYYY-MM-DD key without local-timezone or DST drift. */
export function addNyIsoDays(dayKey, deltaDays) {
  const [y, m, d] = String(dayKey).split("-").map(Number);
  const next = new Date(Date.UTC(y, m - 1, d + deltaDays, 12, 0, 0));
  return `${next.getUTCFullYear()}-${String(next.getUTCMonth() + 1).padStart(2, "0")}-${String(next.getUTCDate()).padStart(2, "0")}`;
}

/** Parse a YYYY-MM-DD string into a safe noon-UTC Date representing that NY calendar day. */
export function nyNoonFromIso(dayKey) {
  const [y, m, d] = String(dayKey).split("-").map(Number);
  return new Date(Date.UTC(y, m - 1, d, 12, 0, 0));
}

function nyOffsetMs(utcMs) {
  const p = nyParts(new Date(utcMs));
  return utcMs - Date.UTC(p.year, p.month - 1, p.day, p.hour, p.minute, p.second);
}

/** Construct a Date for a specific wall-clock time in New York (EST/EDT DST aware). */
export function nyDate(year, month, day, hour = 0, minute = 0, second = 0) {
  const nominal = Date.UTC(year, month - 1, day, hour, minute, second);
  // Probe +4h (EDT) first so repeated fall-back hours resolve to their earlier (EDT) occurrence.
  const firstGuess = nominal + nyOffsetMs(nominal + 4 * 3600 * 1000);
  const refined = nominal + nyOffsetMs(firstGuess);
  const check = nyParts(new Date(refined));
  if (check.year === year && check.month === month && check.day === day && check.hour === hour && check.minute === minute) {
    return new Date(refined);
  }
  return new Date(firstGuess);
}

/** Next occurrence of hour:minute in New York (today in NY, or tomorrow in NY if passed). */
export function nextNyAt(hour, minute, now = new Date()) {
  const today = nyParts(now);
  let target = nyDate(today.year, today.month, today.day, hour, minute, 0);
  if (target < now) {
    const tomorrow = addNyIsoDays(`${today.year}-${String(today.month).padStart(2, "0")}-${String(today.day).padStart(2, "0")}`, 1);
    const [y, m, d] = tomorrow.split("-").map(Number);
    target = nyDate(y, m, d, hour, minute, 0);
  }
  return target;
}

/** Format HH:MM in New York time for <input type="time">. */
export function nyInputValue(value = new Date()) {
  const p = nyParts(value);
  return `${String(p.hour).padStart(2, "0")}:${String(p.minute).padStart(2, "0")}`;
}

export function nyClockText(value, lang, opts = { hour: "numeric", minute: "2-digit" }) {
  const d = validDate(value);
  return d ? d.toLocaleTimeString(lang, { timeZone: NYC_TIME_ZONE, ...opts }) : "";
}

export function nyDateText(value, lang, opts) {
  const d = validDate(value);
  return d ? d.toLocaleDateString(lang, { timeZone: NYC_TIME_ZONE, ...opts }) : "";
}

export function nyDateTimeText(value, lang, opts) {
  const d = validDate(value);
  return d ? d.toLocaleString(lang, { timeZone: NYC_TIME_ZONE, ...opts }) : "";
}
