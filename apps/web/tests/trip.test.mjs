import assert from "node:assert/strict";
import test from "node:test";
import { tripBounds, tripFeatures } from "../src/trip.ts";

test("route bounds use actual path and draw the selected route last", () => {
  const origin = { latitude: 42, longitude: 23 };
  const path = { type: "LineString", coordinates: [[23, 42], [24, 43]] };
  const routes = [{ geometry: path }, { geometry: { ...path, coordinates: [[23, 42], [25, 41]] } }];
  assert.deepEqual(tripBounds(routes), { west: 23, south: 41, east: 25, north: 43 });
  const features = tripFeatures(origin, undefined, routes, 0).features;
  assert.equal(features[1].properties.active, true);
  assert.deepEqual(features[1].geometry, path);
});
