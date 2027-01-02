// N2: when should walking navigation decide "off route"? Compares rules on seeded walks with correlated GPS error,
// using the app's own filterFix, smooth, matchRoute and offRouteCheck.   node study.mjs <repo> [walks] [seeds]
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";
const c = await import(pathToFileURL(resolve(process.argv[2] || ".", "myapp/static/myapp/nav-core.js")).href);
const WALKS = +(process.argv[3] || 300), SEEDS = (process.argv[4] || "919,2027").split(",").map(Number), MODE = process.argv[5] || "report";
const LA = 40.75, LO = -73.99, ML = 111195, MO = ML * Math.cos(LA * Math.PI / 180), DT = 2, PACE = 1.3, WATCH_S = 200;
const ll = (x, y) => [LA + y / ML, LO + x / MO];
const rngOf = (s) => () => { s |= 0; s = (s + 0x6D2B79F5) | 0; let t = Math.imul(s ^ (s >>> 15), 1 | s); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 2 ** 32; };
const gauss = (r) => Math.sqrt(-2 * Math.log(1 - r())) * Math.cos(2 * Math.PI * r());
const STRAIGHT = [[0, 0], [0, 900]], CORNER = [[0, 0], [0, 260], [400, 260]];
// path(t, turnAt) -> [x, y, true heading, moving]; wrong: from turnAt on the walker is off the route
const SCEN = {
  straight: { route: STRAIGHT, path: (t) => [0, PACE * t, 0, true], end: 400 },
  corner: { route: CORNER, path: (t) => (PACE * t < 260 ? [0, PACE * t, 0, true] : [PACE * t - 260, 260, 90, true]), end: 400 },
  waiting: { route: STRAIGHT, path: (t) => (t < 120 ? [0, PACE * t, 0, true] : t < 240 ? [0, PACE * 120, 0, false] : [0, PACE * (t - 120), 0, true]), end: 400 },
  "wrong turn": { route: STRAIGHT, wrong: true, path: (t, k) => (t < k ? [0, PACE * t, 0, true] : [PACE * (t - k), PACE * k, 90, true]) },
  "missed turn": { route: CORNER, wrong: true, at: 260 / PACE, path: (t) => [0, PACE * t, 0, true] },
  "parallel street": { route: STRAIGHT, wrong: true, path: (t, k) => { const e = Math.min(80, Math.max(0, PACE * (t - k))), used = e / PACE; return t < k ? [0, PACE * t, 0, true] : [e, PACE * (t - (e < 80 ? t - k : used)), e < 80 ? 90 : 0, true]; } },
};
const HEAD = { none: null, reliable: { sd: 20, tau: 5 }, unreliable: { sd: 60, tau: 20 }, biased: { sd: 20, tau: 5, bias: 70 } };
const ang = (a) => ((a % 360) + 540) % 360 - 180, rad = (d) => d * Math.PI / 180;

// ----- the rules: (state, {offset, along, rep, blend, heading, moving, route, t}) -> true to reroute -----
const simple = (acc) => (s, f) => c.offRouteCheck(s, f.offset, acc(f), f.t * 1000 + 1e9).reroute;
const RULES = {
  "today (blended)": simple((f) => f.blend),
  "reported": simple((f) => f.rep),
  "Codex trend": (s, f) => { // 0.825x once progress stalls and the offset grows over 25 fix intervals
    (s.h ||= []).push([f.along, f.offset]); if (s.h.length > 26) s.h.shift();
    if (f.rep > 80) return false;
    const o = s.h[0], trend = s.h.length > 25 && f.along - o[0] < 24 && f.offset - o[1] > 25;
    if (f.offset <= Math.max(30, f.rep * (trend ? 0.825 : 1.5))) { s.n = 0; return false; }
    return (s.n = (s.n || 0) + 1) >= 3;
  },
  "reported + heading": (s, f, P) => {
    const base = c.offRouteCheck(s, f.offset, f.rep, f.t * 1000 + 1e9).reroute;
    if (f.rep > 80) return false;
    (s.w ||= []);
    if (f.heading == null || !f.moving) { s.w = []; return base; }
    // the smallest turn between where you're heading and any part of the route you could be on
    const reach = Math.max(30, f.rep), cum = f.route._cum, line = f.route.geometry; let d = 999;
    for (let i = 0; i < line.length - 1; i++) if (cum[i + 1] >= f.along - reach && cum[i] <= f.along + reach) { const x = ang(f.heading - c.bearing(line[i], line[i + 1])); if (Math.abs(x) < Math.abs(d)) d = x; }
    s.w.push([d, f.offset]); (s.past ||= []);
    if (s.w.length > P.fixes) { // what leaves the window is the heading's track record, unless you're already heading away
      const old = s.w.shift(); if (!s.away) { s.past.push(old[0]); if (s.past.length > P.record) s.past.shift(); } }
    if (s.w.length < P.fixes) return base;
    const mean = (list) => { const X = list.reduce((a, q) => a + Math.cos(rad(q)), 0) / list.length, Y = list.reduce((a, q) => a + Math.sin(rad(q)), 0) / list.length; return [Math.hypot(X, Y), Math.abs(Math.atan2(Y, X)) / Math.PI * 180]; };
    const [steady, turn] = mean(s.w.map(([q]) => q));
    s.away = steady > P.steady && turn > P.turn;
    if (!s.away || s.past.length < P.record) return base;
    const [was, off] = mean(s.past); // trusted only if it agreed with the route for the last minute or so
    const grew = f.offset - s.w[0][1];
    return base || (was > P.trust && off < P.agree && f.offset > Math.max(P.min, f.rep * P.share) && grew > P.grew);
  },
};
const BEST = { fixes: 8, steady: 0.9, turn: 50, min: 20, share: 0.5, grew: 6, record: 25, trust: 0.9, agree: 20 };

function walk(rule, P, scen, acc, head, r, tau, honest, rh) {
  const S = SCEN[scen], route = { geometry: S.route.map(([x, y]) => ll(x, y)), steps: [] };
  const sd = acc / 1.515 * honest, turnAt = S.at ?? 60 + Math.floor(r() * 60) * DT, end = S.wrong ? turnAt + WATCH_S : S.end;
  let ex = gauss(r) * sd, ey = gauss(r) * sd, hv = 0; const rho = Math.exp(-DT / tau), q = Math.sqrt(1 - rho * rho) * sd, H = HEAD[head];
  const flt = {}, st = {}; let sm = null, first = null, any = 0;
  const hr = H && Math.exp(-DT / H.tau); if (H) hv = gauss(rh) * H.sd;
  for (let t = 0; t <= end; t += DT) {
    ex = ex * rho + q * gauss(r); ey = ey * rho + q * gauss(r); if (H) hv = hv * hr + Math.sqrt(1 - hr * hr) * H.sd * gauss(rh);
    const [x, y, hd, moving] = S.path(t, turnAt), [lat, lon] = ll(x + ex, y + ey), now = c.filterFix(flt, { lat, lon, accuracy: acc, at: 1e9 + t * 1000 });
    if (!now) continue;
    sm = c.smooth(sm, now); const p = c.matchRoute(route, now, sm);
    if (rule(st, { offset: p.offset, along: p.along, rep: now.accuracy, blend: sm.accuracy, heading: H ? hd + (H.bias || 0) + hv : null, moving, route, t }, P)) { any++; if (first === null) { first = t; break; } }
  }
  return { first, turnAt };
}
const pct = (a, p) => (a.length ? a.sort((x, y) => x - y)[Math.min(a.length - 1, Math.ceil(p * a.length) - 1)] : null);
export function cell(name, P, scen, acc, head, seed, { tau = 40, honest = 1, n = WALKS } = {}) {
  let early = 0, missed = 0; const lat = [];
  for (let i = 0; i < n; i++) { const w = walk(RULES[name], P, scen, acc, head, rngOf(seed * 100003 + i * 7919), tau, honest, rngOf(seed * 200003 + i * 104729 + 1)); // same walks for every rule
    if (!SCEN[scen].wrong) { if (w.first !== null) early++; } else if (w.first !== null && w.first < w.turnAt) early++; else if (w.first === null) missed++; else lat.push(w.first - w.turnAt); }
  return { n, early, missed, p50: pct(lat, .5), p95: pct(lat, .95), caught: lat.length };
}
if (MODE === "tune") {
  for (const acc of [20, 40, 50]) console.log(`base ±${acc}`, cell("reported", BEST, "straight", acc, "none", 7).early, JSON.stringify(cell("reported", BEST, "wrong turn", acc, "none", 7)));
  for (const fixes of [6, 8, 10]) for (const share of [.3, .5]) for (const record of [20, 25]) for (const trust of [.85, .88, .9]) { const P = { ...BEST, fixes, share, record, trust }; const o = [];
    for (const acc of [20, 40, 50]) { const e = (sc, h) => cell("reported + heading", P, sc, acc, h, 7); const W = e("wrong turn", "reliable"); o.push(`±${acc}: ${e("straight", "unreliable").early}/${e("straight", "biased").early}/${e("straight", "reliable").early}/${e("corner", "reliable").early} ${W.p50}/${W.p95}`); }
    console.log(JSON.stringify({ fixes, share, record, trust }), o.join(" | ")); }
} else {
  const rows = []; const A = [5, 20, 40, 50, 100, 160];
  for (const [tau, honest, label] of [[40, 1, "main"], [8, 1, "fast-changing error"], [40, 1.5, "phone claims to be 1.5x better than it is"]])
    for (const seed of SEEDS) for (const acc of (label === "main" ? A : [20, 50])) for (const head of (label === "main" ? ["none", "reliable", "unreliable", "biased"] : ["reliable", "unreliable"])) for (const scen of Object.keys(SCEN)) for (const name of Object.keys(RULES)) {
      if (head !== "none" && name !== "reported + heading") continue; // the others ignore heading
      rows.push({ label, seed, acc, head, scen, name, ...cell(name, BEST, scen, acc, head, seed, { tau, honest }) }); }
  const { writeFileSync } = await import("node:fs"); writeFileSync("/tmp/gps-reroute-rows.json", JSON.stringify(rows)); console.log("cells", rows.length, "walks", rows.length * WALKS);
}
