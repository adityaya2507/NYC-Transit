// Which voice speaks. Unless the rider picks one, it's the device's own, as at the start (e440a49): #85 set the first
// one listed, #272 our own pick and slower, and riders found them worse. The choice by score is for "Clear and slower" and for fallbacks. The lists are modelled on Apple's (names and addresses), not read
// from a phone. Before this, a phone set to English (India) got "Albert", a novelty voice.
import test from "node:test";
import assert from "node:assert/strict";
import { chooseVoice, CLEAR_VOICE, createVoice, isRobotic, VOICE_RATE, voicesForLang } from "./voice.js";

const apple = (name, lang, voiceURI, more = {}) => ({ name, lang, voiceURI, localService: true, default: false, ...more });
const eloquence = (lang, label) => ["Eddy", "Flo", "Grandma", "Reed", "Rocko", "Sandy", "Shelley"]
  .map((name) => apple(`${name} (${label})`, lang, `com.apple.eloquence.${lang}.${name}`));
const novelty = ["Albert", "Bad News", "Bells", "Fred", "Junior", "Kathy", "Zarvox"]
  .map((name) => apple(name, "en-US", `com.apple.speech.synthesis.voice.${name}`));
const samantha = apple("Samantha", "en-US", "com.apple.voice.compact.en-US.Samantha");
const daniel = apple("Daniel", "en-GB", "com.apple.voice.compact.en-GB.Daniel");
const rishi = apple("Rishi", "en-IN", "com.apple.voice.compact.en-IN.Rishi", { default: true });
const byName = (list) => [...list].sort((a, b) => a.name.localeCompare(b.name));
const picked = (list, lang = "en-US") => chooseVoice(list, lang)?.name ?? null;

test("a phone set to English (India): Samantha, not Albert or Eddy", () => {
  assert.equal(picked(byName([...eloquence("en-US", "English (US)"), ...novelty, samantha, daniel, rishi])), "Samantha");
});
test("Chrome gives no address, only the name: the same choice", () => {
  const list = byName([...eloquence("en-US", "English (US)"), ...novelty, samantha]).map((v) => ({ ...v, voiceURI: v.name }));
  assert.equal(picked(list), "Samantha");
});
test("no natural US voice: a natural one from another English region", () => {
  assert.equal(picked([...eloquence("en-US", "English (US)"), rishi]), "Rishi");
});
test("a robotic voice marked as the default doesn't win", () => {
  assert.equal(picked([{ ...novelty[0], default: true }, samantha]), "Samantha");
});
test("translated Eloquence names are known by their address", () => {
  const oma = apple("Oma (Englisch)", "en-US", "com.apple.eloquence.en-US.Grandma");
  assert.equal(isRobotic(oma), true);
  assert.equal(picked([oma, daniel]), "Daniel");
});
test("only robotic voices: guidance still speaks, in the right language", () => {
  assert.equal(picked([...eloquence("en-GB", "English (UK)"), ...eloquence("en-US", "English (US)")]), "Eddy (English (US))");
  assert.equal(picked(eloquence("en-US", "English (US)"), "ht-HT"), null);
});
test("a premium voice is known by its address too", () => {
  assert.equal(picked([samantha, apple("Ava", "en-US", "com.apple.voice.premium.en-US.Ava")]), "Ava");
});
test("Spanish: a natural voice from Spain before a robotic Mexican one", () => {
  assert.equal(picked([...eloquence("es-MX", "Español (México)"), apple("Mónica", "es-ES", "com.apple.voice.compact.es-ES.Monica")], "es-US"), "Mónica");
});
test("the voice list still offers every voice, natural ones first", () => {
  const list = voicesForLang([...novelty, samantha, daniel], "en-US");
  assert.equal(list.length, novelty.length + 2);
  assert.deepEqual(list.slice(0, 2).map((v) => v.name), ["Samantha", "Daniel"]);
});

/** What is asked of the browser for one cue. */
function speak(list, { preferred = null, lang = "en-US", text = "Turn left" } = {}) {
  const spoken = [];
  const synth = { speaking: false, pending: false, paused: false, getVoices: () => list, speak(u) { spoken.push(u); }, cancel() {}, resume() {} };
  class Utterance { constructor(words) { this.text = words; } }
  createVoice({ synth, Utterance, lang: () => lang, preferredVoice: () => preferred }).say(text, { priority: "urgent" });
  return spoken;
}
const phone = [...eloquence("en-US", "English (US)"), ...novelty, samantha, daniel, rishi];

test("automatic: the device's own voice at normal speed, exactly as at the start", () => {
  const [u] = speak(phone);
  assert.deepEqual({ lang: u.lang, voice: u.voice, rate: u.rate, pitch: u.pitch }, { lang: "en-US", voice: undefined, rate: undefined, pitch: undefined });
});
test("automatic in Chrome on a Mac: a natural voice at normal speed, because Chrome itself would use Albert", () => {
  const mac = byName(phone).map((v) => ({ ...v, voiceURI: v.name }));
  const [u] = speak(mac);
  assert.deepEqual([u.voice.name, u.rate, u.pitch], ["Samantha", undefined, undefined]);
  assert.equal(speak(mac, { preferred: "Albert" })[0].voice.name, "Albert", "still there for a rider who picks it");
});
test("automatic in Chrome elsewhere, with no robotic voice listed: left to the device", () => {
  const windows = [{ name: "Microsoft David", lang: "en-US", voiceURI: "Microsoft David", localService: true, default: true }];
  const android = [{ name: "English United States", lang: "en_US", voiceURI: "English United States", localService: true }];
  assert.equal(speak(windows)[0].voice, undefined);
  assert.equal(speak(android)[0].voice, undefined);
});
test("automatic, before the browser has listed its voices: the same", () => {
  const [u] = speak([]);
  assert.deepEqual([u.lang, u.voice, u.rate], ["en-US", undefined, undefined]);
});
test("clear and slower: our pick, a little slower", () => {
  const [u] = speak(phone, { preferred: CLEAR_VOICE });
  assert.deepEqual([u.voice.name, u.rate], ["Samantha", VOICE_RATE]);
});
test("a voice the rider picked: that voice at normal speed", () => {
  const [u] = speak(phone, { preferred: daniel.voiceURI });
  assert.deepEqual([u.voice.name, u.rate], ["Daniel", undefined]);
});
test("a picked voice that is gone from the phone: back to the device's own", () => {
  assert.equal(speak(phone, { preferred: "removed" })[0].voice, undefined);
});
test("no voice for the exact region: one in the right language is set, so the device can't use another language", () => {
  const monica = apple("Mónica", "es-ES", "com.apple.voice.compact.es-ES.Monica");
  assert.equal(speak([samantha, monica], { lang: "es-US" })[0].voice.name, "Mónica");
});
test("no voice for the language: silent", () => {
  assert.equal(speak(phone, { lang: "ht-HT" }).length, 0);
  assert.equal(speak(phone, { lang: "ht-HT", preferred: CLEAR_VOICE }).length, 0);
});
test("the device's own voice can't speak (offline): once more with an installed one, and only once", () => {
  const spoken = speak(phone);
  spoken[0].onerror({ error: "network" });
  assert.equal(spoken[1].voice.name, "Samantha");
  spoken[1].onerror({ error: "network" });
  assert.equal(spoken.length, 2);
});
test("speech that was stopped on purpose isn't said again", () => {
  for (const error of ["interrupted", "canceled", "not-allowed"]) {
    const spoken = speak(phone);
    spoken[0].onerror({ error });
    assert.equal(spoken.length, 1, error);
  }
});
