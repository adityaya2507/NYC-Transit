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

export function normalizeSpeech(text) {
  return String(text || "")
    .replace(/\s+/g, " ")
    .replace(/\bJFK\b/g, "J F K")
    .replace(/\bNYC\b/g, "New York")
    .replace(/\bAirTrain\b/g, "Air Train")
    .replace(/\bLIRR\b/g, "L I R R")
    .replace(/\bMNR\b/g, "M N R")
    .trim();
}

export function voiceScore(voice, code) {
  const want = String(code || "en-US").toLowerCase();
  const have = String(voice?.lang || "").toLowerCase();
  let score = have === want ? 100 : have.split(/[-_]/)[0] === want.split("-")[0] ? 50 : 0;
  if (!score) return 0;
  const name = String(voice?.name || "").toLowerCase();
  if (/natural|enhanced|premium|neural|wavenet|siri/.test(name)) score += 40;
  if (/compact|novelty|boing|bad news|good news|whisper/.test(name)) score -= 30;
  if (voice?.localService) score += 15;
  return score;
}

export function chooseVoice(voices, code) {
  return [...(voices || [])].sort((a, b) => voiceScore(b, code) - voiceScore(a, code))[0] || null;
}

export const expectedMs = (text) => Math.round((text.length / CHARS_PER_SECOND) * 1000) + STUCK_MARGIN_MS;

/**
 * opts: {synth, Utterance, lang(), muted(), now(), setTimer(fn, ms), clearTimer(id)}.
 * Returns {say(text, {priority}), cancel(), resume(), state()}.
 */
export function createVoice(opts = {}) {
  const synth = opts.synth;
  const Utterance = opts.Utterance;
  const now = opts.now || (() => Date.now());
  const setTimer = opts.setTimer || ((fn, ms) => setTimeout(fn, ms));
  const clearTimer = opts.clearTimer || ((id) => clearTimeout(id));
  const muted = opts.muted || (() => false);
  const lang = opts.lang || (() => "en-US");
  let queue = []; // {text, priority, at}
  let current = null; // {text, priority, utterance, watchdog}
  let restart = null; // pending timer after a cancel
  const said = new Map(); // text -> when it was last started
  const preferredVoice = opts.preferredVoice || null;

  const available = () => !!(synth && Utterance);

  function voiceFor(code) {
    try {
      const voices = synth.getVoices?.() || [];
      if (preferredVoice) {
        const preferred = voices.find((v) => v.voiceURI === preferredVoice);
        if (preferred) return preferred;
      }
      return chooseVoice(voices, code);
    } catch (_) {
      return null;
    }
  }

  function finish(entry) {
    if (current !== entry) return; // an old utterance ending after it was replaced
    clearTimer(entry.watchdog);
    current = null;
    next();
  }

  function start(item) {
    const code = lang();
    let u;
    try {
      u = new Utterance(normalizeSpeech(item.text));
      u.lang = code;
      u.rate = 0.92;
      u.pitch = 1;
      const voice = voiceFor(code);
      if (voice) u.voice = voice;
    } catch (_) {
      return next();
    }
    const entry = { ...item, utterance: u, watchdog: null }; // kept here so it isn't garbage-collected mid-sentence
    current = entry;
    said.set(item.text, now());
    u.onend = () => finish(entry);
    u.onerror = () => finish(entry);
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
        try { synth.cancel(); } catch (_) {}
        finish(entry);
      }, expectedMs(item.text));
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

  function say(text, { priority = "normal" } = {}) {
    const words = String(text || "").replace(/\s+/g, " ").trim();
    if (!words || !available() || muted()) return false;
    const level = PRIORITY[priority] ?? PRIORITY.normal;
    const t = now();
    if (current?.text === words || queue.some((q) => q.text === words)) return false;
    if (t - (said.get(words) ?? -Infinity) < REPEAT_WINDOW_MS) return false;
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

  return { say, cancel, resume, state };
}
