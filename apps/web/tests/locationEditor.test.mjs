import assert from "node:assert/strict";
import test from "node:test";
import { parseCoordinates, searchPlaces } from "../src/placeSearch.ts";

test("manual coordinates support negatives and enforce geographic bounds", () => {
  assert.deepEqual(parseCoordinates("42.14226, -24.74991"), { latitude: 42.1423, longitude: -24.7499 });
  assert.equal(parseCoordinates("92, 23"), null);
  assert.equal(parseCoordinates("42, 181"), null);
  assert.equal(parseCoordinates("Sofia, Bulgaria"), null);
  assert.deepEqual(parseCoordinates("25.9° N, 65.0° E"), { latitude: 25.9, longitude: 65 });
  assert.deepEqual(parseCoordinates("25.9 S, 65 W"), { latitude: -25.9, longitude: -65 });
  assert.equal(parseCoordinates("25.9 E, 65 N"), null);
  assert.equal(parseCoordinates("-25.9 N, 65 E"), null);
});

test("place search returns distinguished choices with valid coordinates", async () => {
  const places = await searchPlaces("Sofia, Bulgaria", new AbortController().signal, async (url) => {
    assert.equal(new URL(url).searchParams.get("name"), "Sofia, Bulgaria");
    return Response.json({ results: [
      { name: "Sofia", latitude: 42.69751, longitude: 23.32415, admin1: "Sofia", country: "Bulgaria" },
      { name: "Bad result", latitude: 999, longitude: 20 },
    ] });
  });
  assert.deepEqual(places, [{ name: "Sofia, Bulgaria", latitude: 42.6975, longitude: 23.3241 }]);
});
