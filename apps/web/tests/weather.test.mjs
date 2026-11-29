import assert from "node:assert/strict";
import test from "node:test";
import { coversDemo, getApiWeather, getDeviceLocation, hazardTitle, mapFeatures, weatherQueries } from "../src/weather.ts";
import * as weather from "../src/weather.ts";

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

test("map filters combine multiple weather types with source toggles", () => {
  const geometry = { type: "Polygon", coordinates: [[[0, 0], [1, 0], [1, 1], [0, 0]]] };
  const rain = { id: "rain", type: "HEAVY_RAIN", origin: "APP_GENERATED", severity: "HIGH", geometry };
  const wind = { ...rain, id: "wind", type: "STRONG_WIND", origin: "OFFICIAL" };
  const heat = { ...rain, id: "heat", type: "EXTREME_TEMPERATURE", origin: "OFFICIAL" };
  const hidden = { ...wind, id: "expired", status: "EXPIRED" };
  const selection = new Set(["HEAVY_RAIN", "STRONG_WIND"]);
  assert.deepEqual(
    mapFeatures([rain, wind, heat, hidden], true, true, selection).features.map(feature => feature.properties.id),
    ["rain", "wind"],
  );
  assert.deepEqual(
    mapFeatures([rain, wind, heat, hidden], true, false, selection).features.map(feature => feature.properties.id),
    ["rain"],
  );
});

test("click selection favors higher severity and uses official warnings to break ties", () => {
  const low = { id: "low", severity: "MODERATE", origin: "OFFICIAL" };
  const high = { id: "high", severity: "HIGH", origin: "APP_GENERATED" };
  const official = { id: "official", severity: "HIGH", origin: "OFFICIAL" };
  assert.equal(weather.selectMapHazard([low, high]), "high");
  assert.equal(weather.selectMapHazard([high, official]), "official");
  assert.equal(weather.selectMapHazard([{}, { id: "" }]), undefined);
});

test("forecast risk comes from the hazards route even when point forecasts fail", async () => {
  const risk = { id: "rain", type: "HEAVY_RAIN" };
  const result = await getApiWeather(
    { latitude: 42.6977, longitude: 23.3219 }, 25, new AbortController().signal,
    async (url) => String(url).includes("/hazards?")
      ? Response.json({ partial: false, stale: false, hazards: [risk] })
      : new Response(null, { status: 503 }),
  );
  assert.deepEqual(result.hazards, { partial: false, stale: false, hazards: [risk] });
  assert.equal(result.summary.partial, true);
  assert.equal(result.warnings.partial, true);
});

test("summary hazards remain visible when the separate hazards route fails", async () => {
  const risk = { id: "rain", type: "HEAVY_RAIN" };
  const result = await getApiWeather(
    { latitude: 42.6977, longitude: 23.3219 }, 25, new AbortController().signal,
    async (url) => String(url).includes("/summary?")
      ? Response.json({ hazards: { partial: false, stale: false, hazards: [risk] } })
      : new Response(null, { status: 503 }),
  );
  assert.deepEqual(result.hazards, { partial: true, stale: false, hazards: [risk] });
});

test("forecast risk includes subsequent pages without expanding the requested radius", async () => {
  const urls = [];
  const result = await getApiWeather(
    { latitude: 42.6977, longitude: 23.3219 }, 25, new AbortController().signal,
    async (url) => {
      const parsed = new URL(url, "https://stormwatch.invalid");
      urls.push(parsed);
      if (parsed.pathname.endsWith("/warnings")) return Response.json({ features: [], partial: false, stale: false });
      if (parsed.pathname.endsWith("/summary")) return new Response(null, { status: 503 });
      if (parsed.searchParams.get("offset") === "100") {
        return Response.json({ hazards: [{ id: "second" }], partial: false, stale: false });
      }
      return Response.json({ hazards: [{ id: "first" }], nextOffset: 100, partial: false, stale: false });
    },
  );
  assert.deepEqual(result.hazards.hazards.map(hazard => hazard.id), ["first", "second"]);
  assert.deepEqual(urls.filter(url => url.pathname.endsWith("/hazards")).map(url => url.searchParams.get("radiusKm")), ["25", "25"]);
  assert.equal(urls.find(url => url.pathname.endsWith("/warnings")).searchParams.get("radiusKm"), "25");
});

test("a newly hidden warning cannot intercept a click while the map redraws", () => {
  const warning = { id: "warning", severity: "CRITICAL", origin: "OFFICIAL" };
  const risk = { id: "risk", severity: "MODERATE", origin: "APP_GENERATED" };
  assert.equal(weather.selectMapHazard([warning, risk], new Set(["risk"])), "risk");
});

test("heat and cold can be filtered independently", () => {
  const cold = { id: "cold", type: "EXTREME_TEMPERATURE", temperatureKind: "COLD", origin: "OFFICIAL" };
  const heat = { ...cold, id: "heat", temperatureKind: "HEAT" };
  assert.equal(weather.hazardDisplayType(cold), "COLD_WARNING");
  assert.deepEqual(
    mapFeatures([cold, heat], true, true, new Set(["COLD_WARNING"])).features.map(item => item.properties.id),
    ["cold"],
  );
});

test("selecting orange shows only high severity regions from either source", () => {
  const hazards = ["MODERATE", "HIGH", "CRITICAL"].flatMap((severity) =>
    ["OFFICIAL", "APP_GENERATED"].map((origin) => ({
      id: `${severity}-${origin}`, type: "HEAVY_RAIN", origin, severity,
      geometry: { type: "Point", coordinates: [23, 42] },
    })),
  );
  assert.deepEqual(
    mapFeatures(hazards, true, true, undefined, new Set(["HIGH"])).features.map(({ properties }) => properties.id),
    ["HIGH-OFFICIAL", "HIGH-APP_GENERATED"],
  );
});
