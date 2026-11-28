import assert from "node:assert/strict";
import test from "node:test";
import { demoComparison, googleDirectionsUrl } from "../src/trip.ts";

test("Google directions handoff handles destination with or without an origin", () => {
  const destination = { latitude: 42.15, longitude: 24.75 };
  const url = new URL(googleDirectionsUrl(destination, { latitude: 42.7, longitude: 23.32 }));
  assert.equal(url.origin, "https://www.google.com");
  assert.equal(url.searchParams.get("api"), "1");
  assert.equal(url.searchParams.get("destination"), "42.15,24.75");
  assert.equal(url.searchParams.get("origin"), "42.7,23.32");
  assert.equal(new URL(googleDirectionsUrl(destination)).searchParams.has("origin"), false);
});

test("fixture route exposure uses passage time and reports missing weather coverage", () => {
  const early = demoComparison("2026-11-28T12:00");
  assert.equal(early[0].weather, "warning");
  assert.equal(early[1].weather, "no-overlap");
  assert.equal(demoComparison("2026-11-28T10:00")[0].weather, "no-overlap");
  assert.equal(demoComparison("2026-11-28T16:30")[0].weather, "unknown");
  assert.deepEqual(demoComparison(""), []);
});
