// IN-11 prototype: the /map/ data (stations, line shapes) on MapLibre GL + OpenFreeMap vector tiles.
// Records how long it takes to be usable, for e2e/bench_map.py; nothing else in the app uses this file.
import { LINE_COLORS } from "./components.js";

const started = performance.now();
const STYLE = document.currentScript?.dataset.style || document.querySelector("script[data-style]").dataset.style;
const bench = { started_ms: 0 };
window.__bench = bench;

const map = new window.maplibregl.Map({
  container: "map", style: STYLE, center: [-73.94, 40.72], zoom: 11, minZoom: 9, maxZoom: 18,
  attributionControl: { compact: true },
});
map.addControl(new window.maplibregl.NavigationControl({ showCompass: false }));

const [data] = await Promise.all([
  fetch("/api/map/").then((r) => r.json()),
  new Promise((resolve) => map.once("load", resolve)),
]);
bench.style_and_data_ms = Math.round(performance.now() - started);

const lines = { type: "FeatureCollection", features: [] };
for (const [route, shapes] of Object.entries(data.shapes || {})) {
  for (const shape of shapes) {
    if (shape.length < 2) continue;
    lines.features.push({ type: "Feature", properties: { route, color: LINE_COLORS[route] || "#808183" },
      geometry: { type: "LineString", coordinates: shape.map(([lat, lon]) => [lon, lat]) } });
  }
}
const stations = { type: "FeatureCollection", features: data.stations.filter((s) => Number.isFinite(s.lat)).map((s) => ({
  type: "Feature", properties: { name: s.name, kind: s.kind || "subway", step_free: s.accessibility === "ADA accessible" },
  geometry: { type: "Point", coordinates: [s.lon, s.lat] },
})) };
map.addSource("lines", { type: "geojson", data: lines });
map.addSource("stations", { type: "geojson", data: stations });
map.addLayer({ id: "lines", type: "line", source: "lines", paint: { "line-color": ["get", "color"],
  "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1.5, 14, 4] }, layout: { "line-cap": "round", "line-join": "round" } });
map.addLayer({ id: "stations", type: "circle", source: "stations", filter: ["==", ["get", "kind"], "subway"], paint: {
  "circle-radius": ["interpolate", ["linear"], ["zoom"], 10, 1.5, 14, 5], "circle-color": "#ffffff",
  "circle-stroke-color": ["case", ["get", "step_free"], "#0b6bcb", "#222222"], "circle-stroke-width": 1.5 } });
map.on("click", "stations", (e) => {
  const f = e.features[0];
  new window.maplibregl.Popup().setLngLat(f.geometry.coordinates).setText(f.properties.name).addTo(map);
});

map.once("idle", () => {
  bench.ready_ms = Math.round(performance.now() - started);
  bench.features = { lines: lines.features.length, stations: stations.features.length };
  document.getElementById("bench").textContent =
    `Prototype: usable in ${bench.ready_ms} ms (${bench.features.lines} line shapes, ${bench.features.stations} stations)`;
  document.body.dataset.ready = "1";
});
