/**
 * Spoken navigation cues, one after another (CL-23).
 *
 * Before this, every cue called speechSynthesis.cancel() and then speak(): "the entrance is on your
 * left" was cut off by the next stage's announcement a moment later, "rerouting" cut off a turn,
 * and the same sentence could be said twice in a row. Browsers add their own problems: Chrome can
 * leave speech paused after the page was in the background, an utterance can be garbage-collected
 * before it ends (so `end` never fires), and speak() straight after cancel() is sometimes dropped.
 *
 * Here cues wait their turn by priority. A turn happening now interrupts anything less urgent. A
 * cue that waited too long is dropped rather than said late. Nothing depends on the DOM: the
 * speech engine, clock and timers are passed in, so the tests drive it with fakes.
 */

export const PRIORITY = { info: 0, normal: 1, urgent: 2 };
// "Rerouting" is worth saying only while it's news; a stage announcement keeps for longer;
// a turn or a missed train must still be said even after a long sentence before it.
export const STALE_AFTER_MS = { 0: 4000, 1: 15000, 2: 30000 };
export const REPEAT_WINDOW_MS = 10000; // the same sentence again this soon is left out
export const MAX_QUEUED = 4;
// No `end` event after this long means the engine is stuck (Chrome); move on to the next cue.
export const CHARS_PER_SECOND = 10; // slow speech, so a long sentence isn't cut as "stuck"
export const STUCK_MARGIN_MS = 4000;
export const RESTART_DELAY_MS = 60; // after cancel(), Chrome can drop an immediate speak()
export const VOICE_KEY = "nyc-transit-nav-voice";
const DEVICE_VOICE_FAILED = new Set(["network", "synthesis-failed", "synthesis-unavailable", "voice-unavailable", "language-unavailable"]);
/** The saved choice for "Clear and slower": our own pick of voice, at VOICE_RATE. Anything else speaks at normal speed. */
export const CLEAR_VOICE = "clear";
export const VOICE_RATE = 0.92;
export const VOICE_PITCH = 1;
export const VOICE_LANGS = { en: "en-US", es: "es-US", zh: "zh-CN", bn: "bn-IN", ht: "ht-HT", ru: "ru-RU" };

const SPEECH_SUFFIX = {
  Sq: "Square", Av: "Avenue", Ave: "Avenue", Blvd: "Boulevard", Pkwy: "Parkway",
  Expy: "Expressway", Plz: "Plaza", Tpke: "Turnpike", Rd: "Road",
  Pl: "Place", Hts: "Heights", Ctr: "Center", Pk: "Park", Hwy: "Highway", Ln: "Lane",
};

/** Make NYC transit abbreviations, station/street suffixes, SBS buses, and units natural for speech synthesis without changing display text. */
export function normalizeSpeech(text, code = "en-US") {
  let out = String(text || "")
    .replace(/\s+/g, " ")
    .replace(/\bJFK\b/g, "J F K")
    .replace(/\bAirTrain\b/g, "Air Train")
    .replace(/\bLIRR\b/g, "L I R R")
    .replace(/\bMNR\b/g, "M N R")
    .trim();
  const parsed = parseLangTag(code);
  if (!parsed || parsed.primary === "en") {
    out = out
      .replace(/\bNYC\b/g, "New York")
      .replace(/\b([BMQS]x?\d{1,3})-SBS(?:\s+bus)?\b/gi, "$1 Select Bus Service")
      .replace(/\bSBS\b/g, "Select Bus Service")
      .replace(/\bSelect Bus Service\s+bus\b/gi, "Select Bus Service")
      .replace(/\s+&\s+/g, " and ")
      .replace(/\b(\d+(?:\.\d+)?)\s*ft\b/g, (_, n) => (n === "1" ? "1 foot" : `${n} feet`))
      .replace(/\b(\d+(?:\.\d+)?)\s*mi\b/g, (_, n) => (n === "1" ? "1 mile" : `${n} miles`))
      .replace(/\b(\d+(?:\.\d+)?)\s*km\b/g, (_, n) => (n === "1" ? "1 kilometer" : `${n} kilometers`))
      .replace(/\b(\d+(?:\.\d+)?)\s+m\b(?![A-Za-z])/g, (_, n) => (n === "1" ? "1 meter" : `${n} meters`))
      .replace(/\bSt\.?\s+(?=(?:George|Marks|Nicholas|Johns|John|Lawrence|Ann|Mary|Paul|Luke|James|Clair|Felix)\b)/g, "Saint ")
      .replace(/\bMt\.?\s+(?=[A-Z])/g, "Mount ")
      .replace(/(\S\s)(Sq|Ave?|Blvd|Pkwy|Expy|Plz|Tpke|Rd|Pl|Hts|Ctr|Pk|Hwy|Ln)\b/g, (_, pre, abbr) => `${pre}${SPEECH_SUFFIX[abbr]}`);
  }
  return out;
}

/** Parse primary language, optional 4-letter script, and 2-letter / 3-digit region from a BCP-47 tag safely. */
function parseLangTag(code) {
  if (typeof code !== "string") return null;
  const parts = code.trim().toLowerCase().replace(/_/g, "-").split("-").filter(Boolean);
  if (!parts.length || !/^[a-z]{2,3}$/.test(parts[0])) return null;
  const primary = parts[0];
  let script = "";
  let region = "";
  for (let i = 1; i < parts.length; i += 1) {
    const sub = parts[i];
    if (/^[a-z0-9]$/.test(sub)) break; // BCP-47 extension (-u-, -t-) or private-use (-x-)
    if (!script && !region && /^[a-z]{4}$/.test(sub)) { script = sub; continue; }
    if (!region && (/^[a-z]{2}$/.test(sub) || /^[0-9]{3}$/.test(sub))) { region = sub; continue; }
  }
  return { primary, script, region };
}

// Apple lists its robotic "Eloquence" voices and its novelty voices as ordinary local ones. Chrome gives only the name;
// Safari also gives an address, which works when the name is translated.
const ROBOTIC_NAMES = new Set(["eddy", "flo", "grandma", "grandpa", "reed", "rocko", "sandy", "shelley",
  "albert", "bad news", "bahh", "bells", "boing", "bubbles", "cellos", "deranged", "fred", "good news", "hysterical", "jester",
  "junior", "kathy", "organ", "pipe organ", "princess", "ralph", "superstar", "trinoids", "whisper", "wobble", "zarvox"]);
const ROBOTIC_ADDRESS = /com\.apple\.eloquence|espeak/;

/** A voice that is hard to follow in a noisy street: used only when the language has nothing better. */
export function isRobotic(voice) {
  const name = String(voice?.name || "").toLowerCase();
  const address = String(voice?.voiceURI || "").toLowerCase();
  return ROBOTIC_NAMES.has(name.replace(/\s*\(.*$/, "").trim()) || name.includes("espeak") || ROBOTIC_ADDRESS.test(address);
}

/**
 * Chrome on a Mac, given no voice, speaks with "Albert" (timed on a real Mac, 1 Jan 2027). It lists Apple's voices by name
 * alone; Safari and every iPhone browser give an Apple address as well, and use the voice from the device's settings.
 */
function browserPicksRobotic(voices, code) {
  return voices.some((v) => isRobotic(v) && v.voiceURI === v.name && voiceScore(v, code) > 0);
}

/** Score a speech synthesis voice for a BCP-47 tag; returns 0 when the language does not match. */
export function voiceScore(voice, code) {
  const want = parseLangTag(code || "en-US");
  const have = parseLangTag(voice?.lang);
  if (!want || !have || have.primary !== want.primary) return 0;
  // Cantonese regions (HK / MO) are a different spoken language from Simplified Mandarin (zh-CN),
  // even when written with script or extension subtags such as zh-Hant-HK or zh-Hant-MO.
  if (want.primary === "zh" && want.region === "cn" && (have.region === "hk" || have.region === "mo")) return 0;
  const exactRegion = Boolean(want.region && have.region && have.region === want.region);
  // Below every natural voice, whatever its region (100 or more): a British or Indian voice is easier to follow.
  if (isRobotic(voice)) return exactRegion ? 20 : 10;
  // Exact region tier (1000) beats cross-region tier (100); localService (+200) always beats online name bonuses (<= +50).
  let score = exactRegion ? 1000 : 100;
  if (voice?.localService) score += 200;
  const name = String(voice?.name || "").toLowerCase();
  const address = String(voice?.voiceURI || "").toLowerCase(); // Safari says "premium" or "enhanced" only here
  if (/natural|enhanced|premium|neural|wavenet|siri/.test(`${name} ${address}`)) score += 40;
  if (/compact|novelty/.test(name) || address.includes("super-compact")) score -= 30;
  if (voice?.default) score += 10;
  return Math.max(1, score);
}

/** Return voices matching the target language ordered by quality. */
export function voicesForLang(voices, code) {
  return (voices || [])
    .map((voice, index) => ({ voice, index, score: voiceScore(voice, code) }))
    .filter((item) => item.score > 0)
    .sort((a, b) => b.score - a.score || a.index - b.index)
    .map((item) => item.voice);
}

/** Pick the highest-scoring voice for `code`, or null when none matches (never fall back across languages). */
export function chooseVoice(voices, code) {
  return voicesForLang(voices, code)[0] || null;
}

/** Report spoken-voice readiness: "none" | "pending" | "unavailable" | "ready". */
export function voiceAvailability(synth, code) {
  if (!synth) return "none";
  let voices = [];
  try { voices = synth.getVoices?.() || []; } catch (_) { return "none"; }
  if (!voices.length) return "pending";
  return chooseVoice(voices, code) ? "ready" : "unavailable";
}

export const expectedMs = (text) => Math.round((text.length / CHARS_PER_SECOND) * 1000) + STUCK_MARGIN_MS;

/**
 * opts: {synth, Utterance, lang(), muted(), preferredVoice?(), now(), setTimer(fn, ms), clearTimer(id)}.
 * Returns {say(text, {priority, repeat}), cancel(), resume(), state(), availability()}.
 */
export function createVoice(opts = {}) {
  const synth = opts.synth;
  const Utterance = opts.Utterance;
  const now = opts.now || (() => Date.now());
  const setTimer = opts.setTimer || ((fn, ms) => setTimeout(fn, ms));
  const clearTimer = opts.clearTimer || ((id) => clearTimeout(id));
  const muted = opts.muted || (() => false);
  const lang = opts.lang || (() => "en-US");
  const preferredVoice = typeof opts.preferredVoice === "function"
    ? opts.preferredVoice
    : () => opts.preferredVoice || null;
  let queue = []; // {text, priority, at}
  let current = null; // {text, priority, utterance, watchdog}
  let restart = null; // pending timer after a cancel
  const said = new Map(); // text -> when it was last started

  const available = () => !!(synth && Utterance);

  function readVoices() {
    try { return synth.getVoices?.() || []; } catch (_) { return []; }
  }

  function voiceFor(voices, code, { localOnly = false } = {}) {
    const pool = localOnly ? voices.filter((v) => v?.localService) : voices;
    const wanted = preferredVoice();
    if (wanted) {
      const chosen = pool.find((v) => v.voiceURI === wanted || v.name === wanted);
      if (chosen && voiceScore(chosen, code) > 0) return chosen;
    }
    return chooseVoice(pool, code);
  }

  /**
   * The voice to set, or null to leave it to the device, as navigation did at the start: that's the voice riders know,
   * and the one they may have chosen in the phone's own settings. `best` is our pick for the language.
   */
  function voiceToSet(voices, code, best, localOnly) {
    const wanted = preferredVoice();
    if (!best || localOnly || wanted === CLEAR_VOICE) return best;
    if (wanted && (best.voiceURI === wanted || best.name === wanted)) return best;
    if (browserPicksRobotic(voices, code)) return best;
    // Without a voice for exactly this language and region, the device may fall back to one in another language.
    const exact = voices.some((v) => String(v?.lang || "").replace("_", "-").toLowerCase() === code.toLowerCase());
    return exact ? null : best;
  }

  function finish(entry) {
    if (current !== entry) return; // an old utterance ending after it was replaced
    clearTimer(entry.watchdog);
    current = null;
    next();
  }

  function start(item) {
    const code = lang();
    const voices = readVoices();
    const best = voiceFor(voices, code, { localOnly: Boolean(item.localOnly) });
    // When the browser has reported its installed voices and none match this language,
    // skip speaking rather than letting the OS default read in the wrong language.
    if (voices.length > 0 && !best) return next();
    const voice = voiceToSet(voices, code, best, Boolean(item.localOnly));
    const spoken = normalizeSpeech(item.text, code);
    let u;
    try {
      u = new Utterance(spoken);
      u.lang = code;
      if (preferredVoice() === CLEAR_VOICE) {
        u.rate = VOICE_RATE;
        u.pitch = VOICE_PITCH;
      }
      if (voice) u.voice = voice;
    } catch (_) {
      return next();
    }
    const entry = { ...item, voice, utterance: u, watchdog: null }; // kept here so it isn't garbage-collected mid-sentence
    current = entry;
    said.set(item.text, now());
    u.onend = () => finish(entry);
    u.onerror = (event) => {
      if (current !== entry) return;
      // An online voice that failed, or the device's own when it says it couldn't speak: once more with an installed one.
      const failed = entry.voice ? entry.voice.localService === false : DEVICE_VOICE_FAILED.has(event?.error);
      if (failed && !entry.retried) {
        const localFallback = voiceFor(readVoices(), lang(), { localOnly: true });
        if (localFallback) {
          clearTimer(entry.watchdog);
          current = null;
          start({ ...item, retried: true, localOnly: true });
          return;
        }
      }
      finish(entry);
    };
    try {
      if (synth.paused) synth.resume(); // left paused by the browser after the page was hidden
      synth.speak(u);
    } catch (_) {
      return finish(entry);
    }
    // Armed after speak(): when timers run late (a phone waking up) and fire together, the sentence's
    // own end comes first.
    if (current === entry) {
      entry.watchdog = setTimer(() => {
        if (current !== entry) return;
        clearTimer(entry.watchdog);
        current = null;
        try { synth.cancel(); } catch (_) {}
        next();
      }, expectedMs(spoken));
    }
  }

  function next() {
    if (current || restart !== null) return;
    if (muted()) { queue = []; return; }
    const t = now();
    queue = queue.filter((q) => t - q.at <= STALE_AFTER_MS[q.priority]);
    const item = queue.shift();
    if (item) start(item);
  }

  /** Stop what's being said, then speak after a moment (speak() right after cancel() can be lost). */
  function interrupt() {
    if (current) {
      const old = current;
      current = null;
      clearTimer(old.watchdog);
    }
    try { synth.cancel(); } catch (_) {}
    if (restart !== null) clearTimer(restart);
    restart = setTimer(() => { restart = null; next(); }, RESTART_DELAY_MS);
  }

  function say(text, { priority = "normal", repeat = false } = {}) {
    const words = String(text || "").replace(/\s+/g, " ").trim();
    if (!words || !available() || muted()) return false;
    const level = PRIORITY[priority] ?? PRIORITY.normal;
    const t = now();
    if (current?.text === words || queue.some((q) => q.text === words)) return false;
    if (!repeat && t - (said.get(words) ?? -Infinity) < REPEAT_WINDOW_MS) return false;
    const item = { text: words, priority: level, at: t };
    if (level === PRIORITY.urgent && current && current.priority < level) {
      queue = queue.filter((q) => q.priority >= level); // what it would have said before the turn is old news now
      queue.unshift(item);
      interrupt();
      return true;
    }
    if (!current && restart === null) {
      // Speech from outside navigation (the page reader) or a stuck engine: clear it first.
      let busy = false;
      try { busy = !!(synth.speaking || synth.pending); } catch (_) {}
      if (busy) {
        queue.unshift(item);
        interrupt();
        return true;
      }
      start(item); // straight away, so the first cue stays inside the tap that started navigation (iOS)
      return true;
    }
    // Wait behind anything as urgent; ahead of anything less urgent.
    const at = queue.findIndex((q) => q.priority < level);
    if (at === -1) queue.push(item);
    else queue.splice(at, 0, item);
    if (queue.length > MAX_QUEUED) queue = queue.slice(0, MAX_QUEUED);
    return true;
  }

  function cancel() {
    queue = [];
    if (restart !== null) { clearTimer(restart); restart = null; }
    if (current) { clearTimer(current.watchdog); current = null; }
    try { synth?.cancel(); } catch (_) {}
  }

  function resume() {
    try { if (synth?.paused) synth.resume(); } catch (_) {}
  }

  const state = () => ({ speaking: current?.text || null, queued: queue.map((q) => q.text) });
  const availability = () => (available() ? voiceAvailability(synth, lang()) : "none");

  return { say, cancel, resume, state, availability };
}
