import test from "node:test";
import assert from "node:assert/strict";
import { resolveInitialLang } from "./i18n.js";
import { shouldExpandSheetForSearch } from "./sheet-logic.js";

function memoryStore(initial = {}) {
  const data = { ...initial };
  return {
    getItem: (k) => (k in data ? data[k] : null),
    setItem: (k, v) => { data[k] = String(v); },
  };
}

test("resolveInitialLang normalizes ?lang= case-insensitively and persists valid codes", () => {
  const store = memoryStore();
  assert.equal(resolveInitialLang("?lang=RU", store), "ru");
  assert.equal(store.getItem("nyc-transit-lang"), "ru");
  assert.equal(resolveInitialLang("", store), "ru");
});

test("resolveInitialLang ignores unsupported ?lang= codes and falls back to stored or en", () => {
  const store = memoryStore({ "nyc-transit-lang": "es" });
  assert.equal(resolveInitialLang("?lang=xx", store), "es");
  assert.equal(resolveInitialLang("?lang=xx", memoryStore()), "en");
});

test("shouldExpandSheetForSearch expands only when query has results and was not collapsed", () => {
  assert.equal(shouldExpandSheetForSearch({ query: "", resultCount: 3, sheetHeight: 150, targetHeight: 400 }), false);
  assert.equal(shouldExpandSheetForSearch({ query: "zzzz", resultCount: 0, sheetHeight: 150, targetHeight: 400 }), false);
  assert.equal(shouldExpandSheetForSearch({ query: "Times", resultCount: 4, sheetHeight: 150, targetHeight: 400 }), true);
  assert.equal(shouldExpandSheetForSearch({ query: "Times", resultCount: 4, sheetHeight: 420, targetHeight: 400 }), false);
  assert.equal(shouldExpandSheetForSearch({ query: "Times", resultCount: 4, sheetHeight: 150, targetHeight: 400, collapsedQuery: "Times" }), false);
  assert.equal(shouldExpandSheetForSearch({ query: "Times Sq", resultCount: 4, sheetHeight: 150, targetHeight: 400, collapsedQuery: "Times" }), true);
});
