import assert from "node:assert/strict";
import test from "node:test";
import { crashSummary, tripBounds, tripFeatures } from "../src/trip.ts";

test("route bounds use actual path and draw the selected route last", () => {
  const origin = { latitude: 42, longitude: 23 };
  const path = { type: "LineString", coordinates: [[23, 42], [24, 43]] };
  const routes = [{ geometry: path }, { geometry: { ...path, coordinates: [[23, 42], [25, 41]] } }];
  assert.deepEqual(tripBounds(routes), { west: 23, south: 41, east: 25, north: 43 });
  const features = tripFeatures(origin, undefined, routes, 0).features;
  assert.equal(features[1].properties.active, true);
  assert.deepEqual(features[1].geometry, path);
});

const history = {
  periodStart: "2024-11-29T10:12:06.579270Z", periodEnd: "2026-11-29T10:00:53.933750Z",
  corridorMeters: 250, cellMeters: 500, minimumAccidents: 5,
  source: { provider: "bg-mvr", attribution: "Ministry of the Interior of Bulgaria" },
};
const spot = (accidents, fatalities, injuries, position = [23.4, 42.6]) =>
  ({ position, accidents, fatalities, injuries, latestAt: "2026-11-01T00:00:00Z" });

test("unknown crash history is never reported as no crashes", () => {
  const unavailable = "Crash history is not available for this route.";
  assert.equal(crashSummary({}, history), unavailable);
  assert.equal(crashSummary({ crashHotspots: null }, history), unavailable);
  assert.equal(crashSummary({ crashHotspots: [] }, null), unavailable);
  assert.equal(crashSummary({ crashHotspots: [spot(6, 0, 1)] }, undefined), unavailable);
});

test("an empty hotspot list says none were found, with the period", () => {
  assert.equal(crashSummary({ crashHotspots: [] }, history), "No crash concentrations found on this route since Nov 2024.");
});

test("hotspots are totalled and singular and plural are correct", () => {
  assert.equal(crashSummary({ crashHotspots: [spot(24, 3, 3), spot(7, 1, 4)] }, history),
    "2 crash concentrations since Nov 2024: 31 crashes, 4 deaths, 7 injuries.");
  assert.equal(crashSummary({ crashHotspots: [spot(5, 1, 1)] }, history),
    "1 crash concentration since Nov 2024: 5 crashes, 1 death, 1 injury.");
  assert.equal(crashSummary({ crashHotspots: [spot(5, 0, 0)] }, history),
    "1 crash concentration since Nov 2024: 5 crashes, 0 deaths, 0 injuries.");
});

test("only the selected route's hotspots are drawn, fatal ones in red", () => {
  const line = { type: "LineString", coordinates: [[23, 42], [24, 43]] };
  const routes = [
    { geometry: line, crashHotspots: [spot(24, 3, 3, [23.1, 42.1]), spot(7, 0, 4, [23.2, 42.2])] },
    { geometry: line, crashHotspots: [spot(9, 0, 0, [23.9, 42.9])] },
    { geometry: line },
  ];
  const hotspots = (selected) => tripFeatures(undefined, undefined, routes, selected).features
    .filter((feature) => feature.properties.trip === "hotspot");
  assert.deepEqual(hotspots(0).map((f) => [f.geometry.coordinates, f.properties.color, f.properties.accidents]),
    [[[23.1, 42.1], "#d6334a", 24], [[23.2, 42.2], "#f0a030", 7]]);
  assert.deepEqual(hotspots(1).map((f) => f.geometry.coordinates), [[23.9, 42.9]]);
  assert.deepEqual(hotspots(2), []);
});

test("hotspots are drawn before the origin and destination pins", () => {
  const routes = [{ geometry: { type: "LineString", coordinates: [[23, 42], [24, 43]] }, crashHotspots: [spot(5, 0, 0)] }];
  const kinds = tripFeatures({ latitude: 42, longitude: 23 }, { latitude: 43, longitude: 24 }, routes, 0)
    .features.map((feature) => feature.properties.trip);
  assert.deepEqual(kinds, ["route", "hotspot", "pin", "pin"]);
});
