// url-state.js: pages change their address only when it really changes (BUG-40).
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { replaceUrl } from "./url-state.js";

function fakeWindow(href) {
  const calls = [];
  const win = {
    location: { href },
    history: {
      state: null,
      replaceState(state, _title, url) {
        calls.push(url);
        win.location.href = new URL(url, win.location.href).href;
      },
    },
  };
  return { win, calls };
}

test("the same address is left alone: no history change while the page loads", () => {
  const { win, calls } = fakeWindow("http://127.0.0.1:8000/stops/");
  const url = new URL(win.location.href);
  url.searchParams.delete("line"); // what /stops/ does on load with no line chosen
  assert.equal(replaceUrl(url, win), false);
  assert.deepEqual(calls, []);
});

test("a new choice replaces the address once, and choosing it again does nothing", () => {
  const { win, calls } = fakeWindow("http://127.0.0.1:8000/stops/");
  const url = new URL(win.location.href);
  url.searchParams.set("line", "A");
  assert.equal(replaceUrl(url, win), true);
  assert.equal(win.location.href, "http://127.0.0.1:8000/stops/?line=A");
  assert.equal(replaceUrl(new URL(win.location.href), win), false);
  url.searchParams.delete("line");
  assert.equal(replaceUrl(url, win), true);
  assert.deepEqual(calls, ["http://127.0.0.1:8000/stops/?line=A", "http://127.0.0.1:8000/stops/"]);
});

test("relative addresses and strings work; the history entry's state is kept", () => {
  const { win, calls } = fakeWindow("http://127.0.0.1:8000/stops/?line=A");
  win.history.state = { keep: 1 };
  let seen;
  const replace = win.history.replaceState;
  win.history.replaceState = (state, t, u) => { seen = state; replace(state, t, u); };
  assert.equal(replaceUrl("?line=A", win), false);
  assert.equal(replaceUrl("?line=7", win), true);
  assert.deepEqual(seen, { keep: 1 });
  assert.deepEqual(calls, ["http://127.0.0.1:8000/stops/?line=7"]);
});

test("no window (server-side or a worker): nothing happens", () => {
  assert.equal(replaceUrl("/stops/?line=A", undefined), false);
  assert.equal(replaceUrl("/stops/?line=A", {}), false);
});

test("the stops page changes its address only through replaceUrl", () => {
  const src = readFileSync(new URL("./stops.js", import.meta.url), "utf8");
  assert.ok(!/history\.replaceState|history\.pushState/.test(src), "stops.js must not call history directly");
  assert.match(src, /replaceUrl\(url\)/);
});
