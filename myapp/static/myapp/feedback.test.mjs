import test from "node:test";
import assert from "node:assert/strict";
import { parseHTML } from "linkedom";

const { document, window } = parseHTML('<!doctype html><html lang="en"><body><button id="opener" type="button">Report</button></body></html>');
globalThis.document = document;
globalThis.window = window;
globalThis.localStorage = {
  _m: new Map(),
  getItem(k) { return this._m.has(k) ? this._m.get(k) : null; },
  setItem(k, v) { this._m.set(k, String(v)); },
  removeItem(k) { this._m.delete(k); },
};

const { feedbackBody, FEEDBACK_HELP_TOPICS, FEEDBACK_KINDS, openFeedback } = await import("./feedback.js");
const { setLang } = await import("./i18n.js");
const { NAV_STRINGS } = await import("./i18n-nav.js");

const LOCALES = ["en", "es", "zh", "bn", "ht", "ru"];
const NEW_KEYS = [
  "fb.sending",
  "fb.retry",
  "fb.helpTitle",
  ...FEEDBACK_HELP_TOPICS.flatMap((t) => [t.titleKey, t.bodyKey]),
];

test("a report carries the trip only with consent, and never the page query string", () => {
  const journey = { from: { lat: 40.7 }, to: { id: "338" }, legs: [] };
  const plain = feedbackBody({ kind: "route", message: "  wrong  ", journey, page: "/plan/?from_lat=40.7&to=338#hash", lang: "en" });
  assert.deepEqual(plain, { kind: "route", message: "wrong", page: "/plan/", lang: "en" });
  const stringConsent = feedbackBody({ kind: "route", message: "x", journey, consent: "true" });
  assert.equal("journey" in stringConsent, false);
  const shared = feedbackBody({ kind: "route", message: "x", journey, consent: true });
  assert.equal(shared.consent, true);
  assert.equal(shared.journey, journey);
  assert.equal(feedbackBody({ kind: "bug", message: "y".repeat(3000) }).message.length, 2000);
  assert.equal(FEEDBACK_KINDS.length, 9);
});

test("all six locales provide R30 help, sending, and retry strings", () => {
  assert.deepEqual(
    FEEDBACK_HELP_TOPICS.map((t) => t.id),
    ["gps", "estimates", "buses", "route"],
  );
  for (const lang of LOCALES) {
    for (const key of NEW_KEYS) {
      assert.equal(typeof NAV_STRINGS[lang]?.[key], "string", `${lang} missing ${key}`);
      assert.ok(NAV_STRINGS[lang][key].trim().length > 0, `${lang} empty ${key}`);
    }
  }
});

test("openFeedback renders localized help for weak GPS, estimates, missing buses, and reporting across all six locales", () => {
  for (const lang of LOCALES) {
    setLang(lang);
    document.documentElement.lang = lang;
    const dialog = openFeedback({ kind: "arrival" });
    const summary = dialog.querySelector(".fb-help-toggle");
    const terms = [...dialog.querySelectorAll(".fb-help-term")].map((n) => n.textContent);
    const descs = [...dialog.querySelectorAll(".fb-help-desc")].map((n) => n.textContent);
    assert.equal(summary.textContent, NAV_STRINGS[lang]["fb.helpTitle"]);
    assert.equal(terms.length, 4);
    assert.equal(descs.length, 4);
    for (const topic of FEEDBACK_HELP_TOPICS) {
      assert.ok(terms.includes(NAV_STRINGS[lang][topic.titleKey]), `${lang} missing ${topic.titleKey}`);
      assert.ok(descs.includes(NAV_STRINGS[lang][topic.bodyKey]), `${lang} missing ${topic.bodyKey}`);
    }
    dialog.querySelector("#fb-close").click();
  }
  setLang("en");
  document.documentElement.lang = "en";
});

test("keyboard Escape and close button close the dialog and restore focus to the opener", () => {
  document.body.innerHTML = '<button id="opener" type="button">Report</button>';
  const opener = document.getElementById("opener");
  let focusedOpener = 0;
  opener.focus = () => { focusedOpener += 1; };

  let focusedClose = 0;
  const dialog = openFeedback({ opener });
  assert.equal(dialog.getAttribute("aria-modal"), "true");
  const closeBtn = dialog.querySelector("#fb-close");
  assert.ok(closeBtn);
  const esc = new window.Event("keydown", { bubbles: true, cancelable: true });
  esc.key = "Escape";
  closeBtn.dispatchEvent(esc);
  assert.equal(document.querySelector(".feedback-dialog"), null);
  assert.ok(focusedOpener >= 1);

  // Incomplete submit moves focus to missing control instead of calling fetch
  let calls = 0;
  globalThis.fetch = async () => { calls += 1; return { ok: true, status: 201 }; };
  const dialog2 = openFeedback({ opener });
  const form2 = dialog2.querySelector("form");
  assert.equal(form2.noValidate, true);
  const select = dialog2.querySelector("#fb-kind");
  let focusedSelect = 0;
  select.focus = () => { focusedSelect += 1; };
  form2.dispatchEvent(new window.Event("submit", { cancelable: true }));
  assert.equal(calls, 0);
  assert.equal(focusedSelect, 1);
  assert.equal(dialog2.querySelector("#fb-status").textContent, NAV_STRINGS.en["fb.incomplete"]);
  assert.equal(focusedClose, 0);
  dialog2.querySelector("#fb-close").click();
});

test("consent off/on and single-flight retry guard prevent duplicate reports", async () => {
  document.body.innerHTML = '<button id="opener" type="button">Report</button>';
  const journey = { from: { id: "101", name: "242 St" }, to: { id: "127", name: "Times Sq" }, legs: [{ kind: "ride", route: "1" }] };

  const requests = [];
  let resolvePending;
  let mode = "fail-first";
  globalThis.fetch = async (url, init) => {
    requests.push({ url: String(url), body: JSON.parse(init.body) });
    if (mode === "pending") {
      return new Promise((resolve) => { resolvePending = resolve; });
    }
    if (mode === "fail-first") {
      mode = "ok";
      return { ok: false, status: 500 };
    }
    return { ok: true, status: 201 };
  };

  // 1) Consent OFF by default + fail -> retry without duplicate requests
  const dialog1 = openFeedback({ journey, opener: document.getElementById("opener") });
  dialog1.querySelector('#fb-kind option[value="route"]').selected = true;
  dialog1.querySelector("#fb-message").value = "Missed transfer at 14 St";
  assert.equal(dialog1.querySelector("#fb-consent").checked, false);

  const form1 = dialog1.querySelector("form");
  const send1 = dialog1.querySelector("#fb-send");
  form1.dispatchEvent(new window.Event("submit", { cancelable: true }));
  await new Promise((r) => setTimeout(r, 0));

  assert.equal(requests.length, 1);
  assert.equal(requests[0].url, "/api/feedback/");
  assert.equal("journey" in requests[0].body, false);
  assert.equal(send1.disabled, false);
  assert.equal(send1.textContent, NAV_STRINGS.en["fb.retry"]);
  assert.equal(dialog1.querySelector("#fb-status").textContent, NAV_STRINGS.en["fb.failed"]);
  assert.equal(dialog1.querySelector("#fb-message").value, "Missed transfer at 14 St");

  // Retry succeeds with 1 more POST (total 2) and prevents any duplicate submit afterwards
  form1.dispatchEvent(new window.Event("submit", { cancelable: true }));
  await new Promise((r) => setTimeout(r, 0));
  assert.equal(requests.length, 2);
  assert.ok(dialog1.querySelector(".feedback-thanks"));
  form1.dispatchEvent(new window.Event("submit", { cancelable: true }));
  assert.equal(requests.length, 2);
  dialog1.querySelector("#fb-close").click();

  // 2) Consent ON + concurrent double-submit while in flight -> single POST only
  requests.length = 0;
  mode = "pending";
  const dialog2 = openFeedback({ journey, kind: "arrival" });
  dialog2.querySelector("#fb-message").value = "Bus showed live but was 10m late";
  dialog2.querySelector("#fb-consent").checked = true;
  const form2 = dialog2.querySelector("form");
  form2.dispatchEvent(new window.Event("submit", { cancelable: true }));
  form2.dispatchEvent(new window.Event("submit", { cancelable: true }));
  assert.equal(requests.length, 1);
  assert.equal(requests[0].body.consent, true);
  assert.deepEqual(requests[0].body.journey, journey);
  assert.equal(dialog2.querySelector("#fb-send").getAttribute("aria-busy"), "true");
  resolvePending({ ok: true, status: 201 });
  await new Promise((r) => setTimeout(r, 0));
  assert.ok(dialog2.querySelector(".feedback-thanks"));
  dialog2.querySelector("#fb-close").click();
});
