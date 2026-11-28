import assert from "node:assert/strict";
import test from "node:test";
import { coversDemo, getApiWeather, getDeviceLocation, hazardTitle, mapFeatures, weatherQueries } from "../src/weather.ts";

test("fixture coverage does not present Sofia weather for another location", () => {
  assert.equal(coversDemo({ latitude: 42.6977, longitude: 23.3219 }), true);
  assert.equal(coversDemo({ latitude: 51.5, longitude: -0.13 }), false);
});

test("API requests match the v1 coordinate and radius parameters", () => {
  const query = weatherQueries({ latitude: 42.6977, longitude: 23.3219 }, 25);
  assert.equal(query.get("latitude"), "42.6977");
  assert.equal(query.get("longitude"), "23.3219");
  assert.equal(query.get("radiusKm"), "25");
});

test("hazard and warning toggles accept their own features", () => {
  const hazard = { id: "rain", type: "HEAVY_RAIN", origin: "APP_GENERATED", geometry: {type: "Point", coordinates: [23.3, 42.7]} };
  const warning = { ...hazard, id: "wind", type: "STRONG_WIND", origin: "OFFICIAL" };
  assert.deepEqual(mapFeatures([hazard, warning], false, true).features.map(feature => feature.properties.id), ["wind"]);
  assert.equal(hazardTitle(hazard.type), "Heavy rain");
});

test("available warnings survive an unavailable summary", async () => {
  const warning = { id: "wind", type: "STRONG_WIND" };
  const result = await getApiWeather(
    { latitude: 42.6977, longitude: 23.3219 }, 25, new AbortController().signal,
    async (url) => String(url).includes("/warnings?")
      ? Response.json({ partial: false, stale: false, features: [{ properties: warning }] })
      : new Response(null, { status: 503 }),
  );
  assert.equal(result.summary.partial, true);
  assert.equal(result.summary.current.observation, null);
  assert.deepEqual(result.warnings.features, [{ properties: warning }]);
});

test("device coordinates are rounded and used as the selected location", async () => {
  const result = await getDeviceLocation({
    getCurrentPosition(success) {
      success({ coords: { latitude: 42.142153, longitude: 24.749931 } });
    },
  });
  assert.deepEqual(result, { latitude: 42.1422, longitude: 24.7499, name: "Your location" });
  await assert.rejects(getDeviceLocation({
    getCurrentPosition(_success, failure) { failure({ code: 1 }); },
  }));
});
