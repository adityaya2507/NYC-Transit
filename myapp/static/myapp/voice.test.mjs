import test from 'node:test';
import assert from 'node:assert/strict';
import {
  chooseVoice, createVoice, expectedMs, normalizeSpeech, voiceAvailability, voicesForLang,
  MAX_QUEUED, REPEAT_WINDOW_MS, RESTART_DELAY_MS, STALE_AFTER_MS,
  VOICE_KEY, VOICE_LANGS,
} from './voice.js';

// A fake speechSynthesis that behaves like the real one: cancel() stops the current utterance and
// drops the ones waiting (firing no `end`, as Safari does), speak() queues.
function rig({ voices = [], paused = false } = {}) {
  let clock = 0;
  const timers = new Map();
  let nextId = 1;
  const heard = []; // every utterance that finished being spoken, in order
  const started = [];
  const synth = {
    speaking: false, pending: false, paused, resumed: 0, cancels: 0, queue: [],
    getVoices: () => voices,
    speak(u) { this.queue.push(u); if (!this.speaking) this._go(); },
    _go() { const u = this.queue[0]; if (!u) { this.speaking = false; return; } this.speaking = true; started.push(u.text); },
    cancel() { this.cancels++; this.queue = []; this.speaking = false; },
    resume() { this.paused = false; this.resumed++; },
    finish() { const u = this.queue.shift(); if (!u) return; heard.push(u.text); this.speaking = false; u.onend?.(); if (!this.speaking) this._go(); },
  };
  class Utterance { constructor(text) { this.text = text; } }
  const opts = {
    synth, Utterance, lang: () => 'es-US', muted: () => rig.muted,
    now: () => clock,
    setTimer: (fn, ms) => { const id = nextId++; timers.set(id, { fn, at: clock + ms }); return id; },
    clearTimer: (id) => timers.delete(id),
  };
  const advance = (ms) => {
    const end = clock + ms;
    for (;;) {
      const due = [...timers.entries()].filter(([, t]) => t.at <= end).sort((a, b) => a[1].at - b[1].at)[0];
      if (!due) break;
      clock = due[1].at; timers.delete(due[0]); due[1].fn();
    }
    clock = end;
  };
  rig.muted = false;
  return { synth, voice: createVoice(opts), heard, started, advance };
}

test('a second cue waits for the first instead of cutting it off', () => {
  // Reaching a station: "the entrance is on your left", then the boarding announcement.
  const { synth, voice, heard, advance } = rig();
  voice.say('The entrance is on your left');
  voice.say('Take the F toward Jamaica');
  assert.equal(synth.cancels, 0);
  synth.finish();
  advance(RESTART_DELAY_MS);
  synth.finish();
  assert.deepEqual(heard, ['The entrance is on your left', 'Take the F toward Jamaica']);
});

test('a turn now interrupts a less urgent cue, and old cues it overtakes are dropped', () => {
  const { synth, voice, heard, started, advance } = rig();
  voice.say('In 50 m, turn right onto West 44th Street');
  voice.say('Rerouting', { priority: 'info' });
  voice.say('Turn right onto West 44th Street', { priority: 'urgent' });
  assert.equal(synth.cancels, 1);
  assert.equal(started.length, 1, 'speak() is not called straight after cancel()');
  advance(RESTART_DELAY_MS);
  assert.equal(started.at(-1), 'Turn right onto West 44th Street');
  synth.finish();
  advance(STALE_AFTER_MS[2]);
  assert.deepEqual(heard, ['Turn right onto West 44th Street']);
  assert.deepEqual(voice.state(), { speaking: null, queued: [] });
});

test('rerouting never cuts off a turn; it is dropped if it would come too late', () => {
  const { synth, voice, heard, advance } = rig();
  voice.say('Turn left onto Broadway', { priority: 'urgent' });
  voice.say('Rerouting', { priority: 'info' });
  assert.equal(synth.cancels, 0);
  advance(STALE_AFTER_MS[0] + 1);
  synth.finish();
  assert.deepEqual(heard, ['Turn left onto Broadway']);
});

test('the same sentence twice in a row is said once', () => {
  const { synth, voice, heard, advance } = rig();
  assert.equal(voice.say('You have arrived at Times Sq'), true);
  assert.equal(voice.say('You have arrived at  Times Sq '), false);
  synth.finish();
  assert.equal(voice.say('You have arrived at Times Sq'), false);
  advance(REPEAT_WINDOW_MS);
  assert.equal(voice.say('You have arrived at Times Sq'), true);
  synth.finish();
  assert.equal(heard.length, 2);
});

test('urgent cues keep their order; the queue stays short', () => {
  const { synth, voice, heard } = rig();
  voice.say('Get off at the next stop', { priority: 'urgent' });
  voice.say('Turn right', { priority: 'urgent' });
  for (let i = 0; i < MAX_QUEUED + 3; i++) voice.say(`cue ${i}`);
  assert.equal(voice.state().queued.length, MAX_QUEUED);
  assert.equal(voice.state().queued[0], 'Turn right');
  synth.finish(); synth.finish();
  assert.deepEqual(heard, ['Get off at the next stop', 'Turn right']);
});

test('a stuck engine (no end event) does not silence every later cue', () => {
  const { synth, voice, started, advance } = rig();
  voice.say('Walk to 42 St');
  voice.say('Take the 7 toward Flushing');
  advance(expectedMs('Walk to 42 St') + 1); // `end` never came
  assert.ok(synth.cancels >= 1);
  advance(RESTART_DELAY_MS);
  assert.equal(started.at(-1), 'Take the 7 toward Flushing');
});

test('speech left paused by the browser is resumed; the language and voice are set', () => {
  const voices = [{ lang: 'en-US', name: 'Samantha' }, { lang: 'es-MX', name: 'Paulina' }];
  const { synth, voice } = rig({ voices, paused: true });
  voice.say('Bájate en la próxima parada');
  assert.equal(synth.resumed, 1);
  assert.equal(synth.queue[0].lang, 'es-US');
  assert.equal(synth.queue[0].voice.name, 'Paulina');
});

test('the page reader speaking is cleared first; muting drops what is waiting', () => {
  const { synth, voice, heard, started, advance } = rig();
  synth.speaking = true; // "Read this page" was still talking
  voice.say('Starting: walk to Bryant Park');
  assert.equal(synth.cancels, 1);
  advance(RESTART_DELAY_MS);
  assert.equal(started.at(-1), 'Starting: walk to Bryant Park');
  voice.say('Take the B');
  rig.muted = true;
  synth.finish();
  advance(RESTART_DELAY_MS);
  assert.deepEqual(heard, ['Starting: walk to Bryant Park']);
  assert.equal(voice.say('Take the D'), false);
  rig.muted = false;
});

test('no speech engine, or nothing to say: nothing happens', () => {
  const voice = createVoice({});
  assert.equal(voice.say('Turn left'), false);
  const { voice: v2 } = rig();
  assert.equal(v2.say('   '), false);
  v2.cancel();
});

test('cancel() stops everything, and an old utterance ending late changes nothing', () => {
  const { synth, voice, heard, advance } = rig();
  voice.say('One');
  const first = synth.queue[0];
  voice.say('Two');
  voice.cancel();
  assert.deepEqual(voice.state(), { speaking: null, queued: [] });
  first.onend();
  advance(60000);
  assert.deepEqual(heard, []);
  assert.equal(synth.speaking, false);
});

test('chooseVoice prefers natural voices, avoids cross-language fallback, and normalizeSpeech spells out transit names', () => {
  const voices = [
    { lang: 'en-US', name: 'Alex', localService: true, voiceURI: 'alex' },
    { lang: 'en-US', name: 'Samantha Natural', localService: true, voiceURI: 'samantha' },
    { lang: 'en-GB', name: 'Daniel Enhanced', localService: true, voiceURI: 'daniel' },
  ];
  assert.equal(chooseVoice(voices, 'en-US').voiceURI, 'samantha');
  assert.equal(chooseVoice([{ lang: 'en-US', name: 'Samantha', voiceURI: 'samantha' }], 'bn-IN'), null);
  assert.equal(chooseVoice([{ lang: 'en-US', name: 'Samantha', voiceURI: 'samantha' }], 'zh-CN'), null);
  assert.equal(chooseVoice([{ lang: 'fr-FR', name: 'Thomas', voiceURI: 'thomas' }], VOICE_LANGS.ht), null);
  assert.equal(VOICE_LANGS.ht, 'ht-HT');
  assert.equal(voicesForLang(voices, 'es-US').length, 0);
  assert.equal(normalizeSpeech('Take the JFK AirTrain at NYC'), 'Take the J F K Air Train at New York');
  assert.equal(normalizeSpeech('Take  LIRR  then MNR'), 'Take L I R R then M N R');
});

test('chooseVoice ranks exact region ahead of quality bonuses in another region and honors default voices', () => {
  assert.equal(chooseVoice([
    { lang: 'zh-TW', name: 'Meijia Enhanced', localService: true, voiceURI: 'meijia' },
    { lang: 'zh-CN', name: 'Google 普通话', localService: false, voiceURI: 'google-zh' },
  ], 'zh-CN').voiceURI, 'google-zh');
  assert.equal(chooseVoice([
    { lang: 'zh-HK', name: 'Sinji Enhanced', localService: true, voiceURI: 'sinji' },
  ], 'zh-CN'), null, 'Cantonese zh-HK must not be used for Simplified Mandarin zh-CN');
  assert.equal(chooseVoice([
    { lang: 'en-GB', name: 'Daniel Enhanced', localService: true, voiceURI: 'daniel' },
    { lang: 'en-US', name: 'Google US English', localService: false, voiceURI: 'google-us' },
  ], 'en-US').voiceURI, 'google-us');
  assert.equal(chooseVoice([
    { lang: 'en-IN', name: 'Isha Premium', localService: true, voiceURI: 'isha' },
    { lang: 'en-US', name: 'Samantha Compact', localService: true, voiceURI: 'sam-compact' },
  ], 'en-US').voiceURI, 'sam-compact');
  assert.equal(chooseVoice([
    { lang: 'es-ES', name: 'Mónica Enhanced', localService: true, voiceURI: 'monica-es' },
    { lang: 'es-US', name: 'Google es-US', localService: false, voiceURI: 'google-es' },
  ], 'es-US').voiceURI, 'google-es');
  assert.equal(chooseVoice([
    { lang: 'en-US', name: 'Albert', localService: true, voiceURI: 'albert' },
    { lang: 'en-US', name: 'Samantha', localService: true, default: true, voiceURI: 'samantha-def' },
  ], 'en-US').voiceURI, 'samantha-def');
});

test('voiceAvailability distinguishes missing engine, empty lazy load, unavailable language, and late recovery', () => {
  let list = [];
  let lang = VOICE_LANGS.ht;
  const synth = { getVoices: () => list, speak() {}, cancel() {}, resume() {} };
  class Utterance { constructor(t) { this.text = t; } }
  const voice = createVoice({ synth, Utterance, lang: () => lang });
  assert.equal(voiceAvailability(null, 'en-US'), 'none');
  assert.equal(voice.availability(), 'pending');
  list = [{ lang: 'en-US', name: 'Samantha' }, { lang: 'fr-FR', name: 'Thomas' }];
  assert.equal(voice.availability(), 'unavailable');
  list = [...list, { lang: 'ht-HT', name: 'Creole' }];
  assert.equal(voice.availability(), 'ready');
});

test('createVoice applies a dynamic preferredVoice at normal speed, language safety, and preview queuing', () => {
  const voices = [
    { lang: 'es-US', name: 'Monica', voiceURI: 'monica' },
    { lang: 'es-MX', name: 'Paulina Enhanced', voiceURI: 'paulina' },
    { lang: 'en-US', name: 'Samantha Natural', voiceURI: 'samantha' },
  ];
  let lang = 'es-US';
  let chosen = 'monica';
  const spoken = [];
  const synth = {
    speaking: false, pending: false, paused: false,
    getVoices: () => voices,
    speak(u) { spoken.push(u); u.onend?.(); },
    cancel() {}, resume() {},
  };
  class Utterance { constructor(text) { this.text = text; } }
  const voice = createVoice({ synth, Utterance, lang: () => lang, preferredVoice: () => chosen });
  voice.say('Take LIRR');
  assert.equal(spoken[0].text, 'Take L I R R');
  assert.equal(spoken[0].rate, undefined, 'a picked voice speaks at normal speed');
  assert.equal(spoken[0].voice.voiceURI, 'monica');
  chosen = 'paulina';
  voice.say('Next stop');
  assert.equal(spoken[1].voice.voiceURI, 'paulina');
  // When browser voices are populated and none match Bengali, never let the OS speak in Spanish/English
  lang = 'bn-IN';
  voice.say('পরের স্টপ');
  assert.equal(spoken.length, 2);
  assert.equal(expectedMs(normalizeSpeech('Take LIRR')), expectedMs('Take L I R R'));
});

test('preview queued during navigation never interrupts an active turn, dedupes double-taps, and urgent turn preempts preview', () => {
  const { synth, voice, heard, advance } = rig();
  voice.say('Turn left onto 8 Av', { priority: 'urgent' });
  // Double-clicking Preview while active turn is speaking queues it only once
  assert.equal(voice.say('In 200 feet, turn right toward Times Sq.', { priority: 'info', repeat: true }), true);
  assert.equal(voice.say('In 200 feet, turn right toward Times Sq.', { priority: 'info', repeat: true }), false);
  assert.equal(synth.cancels, 0, 'preview must not cancel the active turn');
  synth.finish();
  advance(RESTART_DELAY_MS);
  assert.equal(voice.state().speaking, 'In 200 feet, turn right toward Times Sq.');
  // Double-clicking while Preview itself is playing also does not re-queue
  assert.equal(voice.say('In 200 feet, turn right toward Times Sq.', { priority: 'info', repeat: true }), false);
  // Urgent cue arriving during preview cuts preview short
  voice.say('Get off at the next stop', { priority: 'urgent' });
  assert.equal(synth.cancels, 1, 'urgent turn preempts preview');
  advance(RESTART_DELAY_MS);
  synth.finish();
  assert.deepEqual(heard, ['Turn left onto 8 Av', 'Get off at the next stop']);
  // After finishing, Preview can still be replayed cleanly (without waiting 10s repeat cooldown)
  assert.equal(voice.say('In 200 feet, turn right toward Times Sq.', { priority: 'info', repeat: true }), true);
});

test('GM-13 voice i18n keys exist in all six languages and settings UI handles toggle, picker, voiceschanged, unavailable language, preview, and reset', async () => {
  const { parseHTML } = await import('linkedom');
  const { LANGUAGES } = await import('./i18n.js');
  const { NAV_STRINGS } = await import('./i18n-nav.js');
  for (const code of Object.keys(LANGUAGES)) {
    for (const key of ['set.voice', 'set.voiceHint', 'set.voicePick', 'set.voiceAuto', 'set.voiceClear', 'set.voicePreview', 'set.voiceSample', 'set.voiceNoLang']) {
      assert.ok(NAV_STRINGS[code][key], `${code} has ${key}`);
    }
  }

  const { document, window: win } = parseHTML('<!doctype html><html><body></body></html>');
  const prevWin = globalThis.window;
  const prevDoc = globalThis.document;
  const prevStorage = globalThis.localStorage;
  const store = new Map([[VOICE_KEY, 'v2']]);
  const storage = {
    getItem: (k) => (store.has(k) ? store.get(k) : null),
    setItem: (k, v) => store.set(k, String(v)),
    removeItem: (k) => store.delete(k),
  };
  let list = [];
  const listeners = new Map();
  const previewSpoken = [];
  class Utterance { constructor(text) { this.text = text; } }
  Object.defineProperty(win, 'SpeechSynthesisUtterance', { value: Utterance, configurable: true });
  Object.defineProperty(win, 'CustomEvent', {
    value: class CustomEvent extends win.Event {
      constructor(type, init = {}) { super(type, init); this.detail = init.detail; }
    },
    configurable: true,
  });
  Object.defineProperty(win, 'speechSynthesis', {
    value: {
      paused: false, speaking: false, pending: false,
      getVoices: () => list,
      addEventListener: (ev, fn) => listeners.set(ev, fn),
      removeEventListener: (ev, fn) => { if (listeners.get(ev) === fn) listeners.delete(ev); },
      cancel() {}, resume() {},
      speak(u) { previewSpoken.push(u); u.onend?.(); },
    },
    configurable: true,
  });
  // linkedom <dialog> needs showModal() and close() stubs
  win.HTMLElement.prototype.showModal = function showModal() { this.setAttribute('open', ''); };
  win.HTMLElement.prototype.close = function close() {
    this.removeAttribute('open');
    this.dispatchEvent(new win.Event('close'));
  };
  globalThis.window = win;
  globalThis.document = document;
  globalThis.localStorage = storage;

  try {
    const { openNavSettings, resetNavSettings } = await import('./nav-settings.js');
    const dialog = openNavSettings();
    const toggleInput = dialog.querySelector('.set-toggle input[type="checkbox"]');
    assert.ok(toggleInput, 'voice on/off toggle kept');
    const select = dialog.querySelector('#set-voice-select');
    const previewBtn = dialog.querySelector('.set-voice-row .btn');
    const statusNote = dialog.querySelector('.set-voice-status');
    assert.ok(select, 'voice select exists');
    assert.ok(dialog.querySelector('label[for="set-voice-select"]'), 'select has explicit label');
    assert.equal(dialog.querySelector('.set-voice-group legend'), null, 'no duplicate legend announced alongside select label');
    assert.equal(select.options[0].value, '');
    assert.equal(select.options[0].textContent, NAV_STRINGS.en['set.voiceAuto']);
    assert.equal(select.options.length, 2, 'starts with Automatic and Clear and slower when getVoices() is []');
    assert.equal(select.options[1].value, 'clear');
    assert.equal(select.options[1].textContent, NAV_STRINGS.en['set.voiceClear']);
    assert.equal(statusNote.hidden, true, 'no missing-language error while voices still empty');

    // Non-empty voice list with zero matching English voices -> honest unavailable notice
    list = [{ lang: 'bn-IN', name: 'Tanisha', voiceURI: 'v3' }];
    listeners.get('voiceschanged')?.();
    assert.equal(select.disabled, true);
    assert.equal(previewBtn.disabled, true);
    assert.equal(statusNote.hidden, false);
    assert.equal(statusNote.textContent, NAV_STRINGS.en['set.voiceNoLang']);

    // Async voiceschanged populates matching voices, clears unavailable note, and restores saved selection
    list = [
      { lang: 'en-US', name: 'Fred', voiceURI: 'v1' },
      { lang: 'en-US', name: 'Ava Natural', voiceURI: 'v2', localService: true },
      { lang: 'bn-IN', name: 'Tanisha', voiceURI: 'v3' },
    ];
    listeners.get('voiceschanged')?.();
    assert.equal(select.disabled, false);
    assert.equal(previewBtn.disabled, false);
    assert.equal(statusNote.hidden, true);
    assert.equal(select.options.length, 4, 'filtered to English voices + Automatic + Clear and slower');
    assert.equal(select.value, 'v2', 'restored saved voiceURI');

    previewBtn.click();
    assert.equal(previewSpoken.length, 1);
    assert.equal(previewSpoken[0].rate, undefined, 'a picked voice speaks at normal speed');
    assert.equal(previewSpoken[0].voice.voiceURI, 'v2');

    resetNavSettings();
    assert.equal(storage.getItem(VOICE_KEY), null);
    dialog.close();
    assert.equal(listeners.has('voiceschanged'), false, 'listener cleaned up on close');
  } finally {
    globalThis.window = prevWin;
    globalThis.document = prevDoc;
    globalThis.localStorage = prevStorage;
  }
});

test('localService outranks online natural voices and onerror retries failed online voice locally', () => {
  const edgeVoices = [
    { lang: 'en-US', name: 'Microsoft David - English (United States)', localService: true, default: true, voiceURI: 'david' },
    { lang: 'en-US', name: 'Microsoft Zira - English (United States)', localService: true, default: false, voiceURI: 'zira' },
    { lang: 'en-US', name: 'Microsoft Aria Online (Natural) - English (United States)', localService: false, default: false, voiceURI: 'aria-online' },
  ];
  assert.equal(chooseVoice(edgeVoices, 'en-US').voiceURI, 'david', 'installed default local voice beats Aria Online');
  assert.equal(chooseVoice(edgeVoices.slice(1), 'en-US').voiceURI, 'zira', 'non-default local voice still beats online Natural voice');

  // If user picked an online voice and it fails via onerror (e.g. underground), retry once with best local match
  let voices = edgeVoices;
  const spoken = [];
  const synth = {
    speaking: false, pending: false, paused: false,
    getVoices: () => voices,
    speak(u) { spoken.push(u); },
    cancel() {}, resume() {},
  };
  class Utterance { constructor(t) { this.text = t; } }
  const v = createVoice({ synth, Utterance, lang: () => 'en-US', preferredVoice: () => 'aria-online' });
  assert.equal(v.say('Turn right onto Broadway', { priority: 'urgent' }), true);
  assert.equal(spoken.length, 1);
  assert.equal(spoken[0].voice.voiceURI, 'aria-online');
  spoken[0].onerror();
  assert.equal(spoken.length, 2, 'onerror on online voice immediately retries locally');
  assert.equal(spoken[1].voice.voiceURI, 'david');
  spoken[1].onerror();
  assert.equal(spoken.length, 2, 'retry guard prevents infinite loop if local also errors');

  // When only an online voice exists for the target language (e.g. ht-HT alongside local en-US),
  // onerror must NOT retry with an unset voice (which would speak Creole in the English browser default).
  const htAndEnVoices = [
    edgeVoices[0],
    { lang: 'ht-HT', name: 'Haitian Online (Natural)', localService: false, default: false, voiceURI: 'ht-online' },
  ];
  const spokenHt = [];
  const synth2 = {
    speaking: false, pending: false, paused: false,
    getVoices: () => htAndEnVoices,
    speak(u) { spokenHt.push(u); },
    cancel() { spokenHt[0]?.onerror?.(); },
    resume() {},
  };
  let timerFn = null;
  const v2 = createVoice({
    synth: synth2, Utterance, lang: () => 'ht-HT',
    setTimer: (fn) => { timerFn = fn; return 1; },
    clearTimer: () => {},
  });
  v2.say('Desann nan pwochen estasyon an', { priority: 'urgent' });
  assert.equal(spokenHt.length, 1);
  assert.equal(spokenHt[0].voice, undefined, "left to the device, which lists a Creole voice");
  assert.equal(spokenHt[0].lang, 'ht-HT');
  spokenHt[0].onerror();
  assert.equal(spokenHt.length, 1, 'no local ht-HT voice -> exactly one speak call, never fallback to default en-US');

  // Watchdog cancel firing synchronous onerror on a stuck online voice must not retry it either
  let voices3 = edgeVoices;
  const spokenWatchdog = [];
  const synth3 = {
    speaking: false, pending: false, paused: false,
    getVoices: () => voices3,
    speak(u) { spokenWatchdog.push(u); },
    cancel() { spokenWatchdog[0]?.onerror?.(); },
    resume() {},
  };
  const v3 = createVoice({
    synth: synth3, Utterance, lang: () => 'en-US', preferredVoice: () => 'aria-online',
    setTimer: (fn) => { timerFn = fn; return 1; },
    clearTimer: () => {},
  });
  v3.say('Turn left onto 7 Av', { priority: 'urgent' });
  assert.equal(spokenWatchdog.length, 1);
  timerFn();
  assert.equal(spokenWatchdog.length, 1, 'watchdog cancel with synchronous onerror must not retry stuck utterance');
});

test('BCP-47 script/extension region guard rejects zh-Hant-HK/MO (auto & saved) while keeping zh-Hans-CN and safe invalid-tag handling', () => {
  for (const bad of ['zh-Hant-HK', 'zh-Hant-MO', 'zh-HK-u-sd-hkhk', 'zh_hant_mo']) {
    assert.equal(chooseVoice([{ lang: bad, name: 'Enhanced', voiceURI: 'bad' }], 'zh-CN'), null, `${bad} must be rejected for zh-CN`);
  }
  assert.equal(
    chooseVoice([{ lang: 'zh-Hans-CN', name: 'Tingting', localService: true, voiceURI: 'hans-cn' }], 'zh-CN').voiceURI,
    'hans-cn',
    'zh-Hans-CN must match zh-CN exact region',
  );
  for (const invalid of ['', null, undefined, '---', '123', '!!!']) {
    assert.equal(chooseVoice([{ lang: invalid, name: 'Broken', voiceURI: 'x' }], 'zh-CN'), null);
  }

  // Verify saved preferredVoice also rejects zh-Hant-HK/MO and falls back to zh-Hans-CN
  const voices = [
    { lang: 'zh-Hant-HK', name: 'Sinji Enhanced', voiceURI: 'sinji-hk', localService: true },
    { lang: 'zh-Hant-MO', name: 'Macao Enhanced', voiceURI: 'macao-mo', localService: true },
    { lang: 'zh-Hans-CN', name: 'Tingting', voiceURI: 'tingting-cn', localService: true },
  ];
  const spoken = [];
  const synth = {
    speaking: false, pending: false, paused: false,
    getVoices: () => voices,
    speak(u) { spoken.push(u); u.onend?.(); },
    cancel() {}, resume() {},
  };
  class Utterance { constructor(t) { this.text = t; } }
  let saved = 'sinji-hk';
  const v = createVoice({ synth, Utterance, lang: () => 'zh-CN', preferredVoice: () => saved });
  v.say('向右转');
  assert.equal(spoken[0].voice.voiceURI, 'tingting-cn', 'saved zh-Hant-HK preference is rejected for zh-CN');
  saved = 'macao-mo';
  v.say('下一站下车');
  assert.equal(spoken[1].voice.voiceURI, 'tingting-cn', 'saved zh-Hant-MO preference is rejected for zh-CN');
});

test('set.voiceSample across all six languages is a neutral status phrase without turn directions', async () => {
  const { LANGUAGES } = await import('./i18n.js');
  const { NAV_STRINGS } = await import('./i18n-nav.js');
  const forbidden = /(?:turn right|turn left|200 feet|times sq|gira a la derecha|向右转|时报广场|ডানে ঘুরে|vire adwat|поверните направо)/i;
  for (const code of Object.keys(LANGUAGES)) {
    const sample = NAV_STRINGS[code]['set.voiceSample'];
    assert.ok(sample && sample.length > 8, `${code} has non-empty neutral preview`);
    assert.doesNotMatch(sample, forbidden, `${code} preview must not sound like a live turn command`);
  }
});

test('normalizeSpeech expands NYC avenue/station abbreviations, SBS routes, and units for English without lookbehinds, breaking N7 tokens, or bleeding across languages', async () => {
  const { readFileSync } = await import('node:fs');
  const voiceSrc = readFileSync(new URL('./voice.js', import.meta.url), 'utf8');
  assert.doesNotMatch(voiceSrc, /\(\?<=|\(\?<!/, 'voice.js must stay compatible with iOS Safari < 16.4 (no regex lookbehind)');
  assert.equal(normalizeSpeech('In 150 ft, turn left onto Lexington Av.'), 'In 150 feet, turn left onto Lexington Avenue.');
  assert.equal(normalizeSpeech('Walk 0.3 mi via 1 Av & W 35 St toward Times Sq-42 St'), 'Walk 0.3 miles via 1 Avenue and W 35 St toward Times Square-42 St');
  assert.equal(normalizeSpeech('Continue 120 m on Queens Blvd toward St George'), 'Continue 120 meters on Queens Boulevard toward Saint George');
  assert.equal(normalizeSpeech('Take the M15-SBS bus toward South Ferry'), 'Take the M15 Select Bus Service toward South Ferry');
  assert.equal(normalizeSpeech('Board Atlantic Av-Barclays Ctr, Jackson Hts-Roosevelt Av, Astor Pl, Kings Hwy, Mt Eden Av'), 'Board Atlantic Avenue-Barclays Center, Jackson Heights-Roosevelt Avenue, Astor Place, Kings Highway, Mount Eden Avenue');
  assert.equal(normalizeSpeech('Take the E train or W train toward Canal Ave'), 'Take the E train or W train toward Canal Avenue');
  // Non-English voices keep universal transit initials while avoiding English street/unit words
  assert.equal(normalizeSpeech('En 150 pies, toma el LIRR desde JFK hacia Lexington Av', 'es-US'), 'En 150 pies, toma el L I R R desde J F K hacia Lexington Av');
  assert.equal(normalizeSpeech('Nan 50 m, pran MNR nan NYC', 'ht-HT'), 'Nan 50 m, pran M N R nan NYC');
});
