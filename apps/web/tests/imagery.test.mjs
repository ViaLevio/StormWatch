import assert from "node:assert/strict";
import test from "node:test";
import { framesInOrder, getApiLayers, isRecentSatelliteCapture, rasterFrame, imageryLayers } from "../src/imagery.ts";

const point = { latitude: 42.6977, longitude: 23.3219 };
const now = Date.parse("2026-11-28T09:00:00Z");
const frame = {
  id: "radar-1", format: "RASTER", crs: "EPSG:3857", bbox: [22, 41, 29, 45],
  observedAt: "2026-11-28T08:45:00Z", stale: false,
  source: { attribution: "Sample radar" },
  tileUrlTemplate: "https://example.org/radar/{z}/{x}/{y}.png",
};

test("catalog requests use the selected v1 point and preserve independent failures", async () => {
  const catalog = { stale: false, partial: true, layers: [] };
  assert.deepEqual(await getApiLayers(point, new AbortController().signal, async (url) => {
    assert.equal(url, "/api/v1/weather/layers?latitude=42.6977&longitude=23.3219");
    return Response.json(catalog);
  }), catalog);
  await assert.rejects(getApiLayers(point, new AbortController().signal, async () => new Response(null, { status: 503 })));
});

test("imagery only shows catalog radar and satellite frames in actual time order", () => {
  const radar = { id: "radar", type: "RADAR", frames: [frame, { ...frame, id: "earlier", observedAt: "2026-11-28T08:30:00Z" }] };
  assert.deepEqual(imageryLayers({ layers: [radar, { id: "warning", type: "WARNING" }] }), [radar]);
  assert.deepEqual(framesInOrder(radar).map(item => item.frame.id), ["earlier", "radar-1"]);
});

test("only supported, unexpired imagery covering the point becomes a tile source", () => {
  assert.deepEqual(rasterFrame(frame, point, now), { status: "ready", url: frame.tileUrlTemplate, bounds: frame.bbox });
  const legacy = { ...frame, tileUrlTemplate: "https://tiles.example.invalid/radar/{z}/{x}/{y}.png" };
  assert.equal(rasterFrame(legacy, point, now).status, "placeholder");
  assert.equal(rasterFrame({ ...frame, expiresAt: "2026-11-28T09:00:00Z" }, point, now).status, "expired");
  assert.equal(rasterFrame({ ...frame, crs: "EPSG:4326" }, point, now).status, "unsupported");
  assert.equal(rasterFrame({ ...frame, tileUrlTemplate: "//elsewhere.test/{z}/{x}/{y}" }, point, now).status, "unsupported");
  assert.equal(rasterFrame(frame, { latitude: 50, longitude: 20 }, now).status, "uncovered");
});

test("local satellite metrics have a 48-hour freshness limit", () => {
  const now = Date.parse("2026-11-29T12:00:00Z");
  assert.equal(isRecentSatelliteCapture("2026-11-28T12:00:00Z", now), true);
  assert.equal(isRecentSatelliteCapture("2026-11-27T12:00:00Z", now), false);
  assert.equal(isRecentSatelliteCapture("2026-11-30T12:00:00Z", now), false);
  assert.equal(isRecentSatelliteCapture("invalid", now), false);
});
