// Which voice speaks when the rider hasn't picked one. The lists are modelled on Apple's (names and addresses), not read
// from a phone. Before this, a phone set to English (India) got "Albert", a novelty voice.
import test from "node:test";
import assert from "node:assert/strict";
import { chooseVoice, isRobotic, voicesForLang } from "./voice.js";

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
