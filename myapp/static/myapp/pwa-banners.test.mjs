import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { parseHTML } from "linkedom";

const dir = path.dirname(new URL(import.meta.url).pathname);

const { window, document } = parseHTML('<!doctype html><html><body><select id="lang"><option value="en">en</option><option value="es">es</option><option value="ru">ru</option></select></body></html>');
globalThis.window = window;
globalThis.document = document;
let online = false;
Object.defineProperty(globalThis, "navigator", {
  configurable: true,
  value: {
    get onLine() { return online; },
    standalone: false,
  },
});
globalThis.localStorage = { getItem: () => null, setItem: () => {} };

const { setLang, STRINGS } = await import("./i18n.js");
const { refreshBanners, renderBanner, showUpdate } = await import("./net.js");

test("pwa.css hides update banner during navigation, tucks offline pill safely, and sets 44px mobile controls", () => {
  const css = fs.readFileSync(path.join(dir, "pwa.css"), "utf8");
  assert.match(css, /body\.navigating\s+\.install-banner,\s*body\.navigating\s+\.update-banner\s*\{\s*display:\s*none;/);
  assert.match(css, /body\.navigating\s+\.offline-banner\s*\{[^}]*bottom:\s*calc\(55dvh \+ 8px\)[^}]*pointer-events:\s*none/);
  assert.match(css, /\.update-banner\s+\.btn\.small,\s*\.install-banner\s+\.btn\.small\s*\{\s*min-height:\s*44px;/);
  assert.match(css, /\.update-banner\s+\.pwa-dismiss,[\s\S]*?width:\s*44px;\s*height:\s*44px;\s*min-height:\s*44px;/);
  assert.match(css, /\.pwa-copy\s*\{[^}]*overflow-wrap:\s*break-word/);
});

test("net.js renders update, install, and offline banners and re-translates all open banners across languages", async () => {
  setLang("en");
  online = false;
  renderBanner();
  assert.equal(document.getElementById("offline-banner").textContent, STRINGS.en["net.offline"]);

  // Trigger install banner via beforeinstallprompt before update banner exists
  const evt = new window.Event("beforeinstallprompt");
  evt.preventDefault = () => {};
  evt.prompt = async () => {};
  evt.userChoice = Promise.resolve({ outcome: "dismissed" });
  window.dispatchEvent(evt);

  const install = document.getElementById("install-banner");
  assert.ok(install);
  assert.equal(install.getAttribute("aria-label"), STRINGS.en["net.installTitle"]);
  assert.equal(install.querySelector(".btn").textContent, STRINGS.en["net.installAction"]);

  const langSelect = document.getElementById("lang");
  langSelect.addEventListener("change", () => setLang("es"));
  langSelect.dispatchEvent(new window.Event("change"));
  await Promise.resolve();

  assert.equal(document.getElementById("offline-banner").textContent, STRINGS.es["net.offline"]);
  assert.equal(install.getAttribute("aria-label"), STRINGS.es["net.installTitle"]);
  assert.equal(install.querySelector(".pwa-copy strong").textContent, STRINGS.es["net.installTitle"]);
  assert.equal(install.querySelector(".pwa-copy span").textContent, STRINGS.es["net.installHint"]);
  assert.equal(install.querySelector(".btn").textContent, STRINGS.es["net.installAction"]);
  assert.equal(install.querySelector(".pwa-dismiss").getAttribute("aria-label"), STRINGS.es["net.installDismiss"]);

  // Showing update banner dismisses install banner and switches cleanly across languages
  showUpdate();
  assert.equal(document.getElementById("install-banner"), null);
  const update = document.getElementById("update-banner");
  assert.ok(update);
  assert.equal(update.getAttribute("aria-live"), "polite");
  assert.equal(update.querySelector(".pwa-copy strong").textContent, STRINGS.es["net.updated"]);
  assert.equal(update.querySelector(".btn").textContent, STRINGS.es["net.reload"]);

  for (const code of ["zh", "bn", "ht", "ru"]) {
    setLang(code);
    refreshBanners();
    assert.equal(document.getElementById("offline-banner").textContent, STRINGS[code]["net.offline"]);
    assert.equal(update.querySelector(".pwa-copy strong").textContent, STRINGS[code]["net.updated"]);
    assert.equal(update.querySelector(".pwa-copy span").textContent, STRINGS[code]["net.updatedHint"]);
    assert.equal(update.querySelector(".btn").textContent, STRINGS[code]["net.reload"]);
    assert.equal(update.querySelector(".pwa-dismiss").getAttribute("aria-label"), STRINGS[code]["net.later"]);
  }

  online = true;
  renderBanner();
  assert.equal(document.getElementById("offline-banner"), null);
  setLang("en");
});
