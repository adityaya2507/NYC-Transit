import test from "node:test";
import assert from "node:assert/strict";

function fakeElement(tag) {
  const attrs = {};
  const listeners = {};
  return {
    tagName: tag.toUpperCase(),
    className: "",
    tabIndex: -1,
    hidden: false,
    dataset: {},
    style: { setProperty() {} },
    children: [],
    setAttribute(k, v) { attrs[k] = String(v); },
    getAttribute(k) { return attrs[k]; },
    addEventListener(type, fn) { (listeners[type] ||= []).push(fn); },
    dispatch(type, event = {}) { (listeners[type] || []).forEach((fn) => fn(event)); },
    append(...nodes) { this.children.push(...nodes); },
    appendChild(node) { this.children.push(node); return node; },
  };
}

test("walk miniMap is focusable, omits nested attribution, and activates on Enter before lazy build", async () => {
  const prevDoc = globalThis.document;
  const prevL = globalThis.L;
  let mapOpts = null;
  globalThis.document = {
    createElement: (tag) => fakeElement(tag),
    createTextNode: (text) => ({ textContent: text }),
  };
  globalThis.L = {
    map: (_el, opts) => { mapOpts = opts; return { fitBounds() {} }; },
    tileLayer: () => ({ addTo() {} }),
    polyline: () => ({ addTo() {} }),
    marker: () => ({ addTo() {} }),
    divIcon: () => ({}),
  };

  try {
    const { miniMap, walkCard } = await import("./walk.js");
    let opened = null;
    const geom = [[40.75, -73.99], [40.755, -73.987]];
    const box = miniMap({ geometry: geom }, { to: { name: "Times Sq" } }, (g) => { opened = g; });

    assert.equal(box.getAttribute("role"), "button");
    assert.equal(box.tabIndex, 0);
    assert.equal(box.hidden, false);

    let prevented = false;
    box.dispatch("keydown", { key: "Enter", preventDefault() { prevented = true; } });
    assert.equal(prevented, true);
    assert.deepEqual(opened, geom);

    // Wait one tick for lazy build to run and verify attributionControl is disabled
    await new Promise((r) => setTimeout(r, 20));
    assert.equal(mapOpts?.attributionControl, false);

    const card = walkCard({ walk_only: true, minutes: 8, walk_m: 600, arrive_at: 1700000000 });
    assert.ok(card.className.includes("route-card"));
  } finally {
    globalThis.document = prevDoc;
    globalThis.L = prevL;
  }
});
