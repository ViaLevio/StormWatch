import test from "node:test";
import assert from "node:assert/strict";
import { googleTileUrl } from "../src/googleTiles.ts";

const imagery = { url: "/tiles/{z}/{x}/{y}.png", bounds: [20, 40, 30, 45], attribution: "Test" };

test("Google imagery wraps longitude and skips tiles outside provider coverage", () => {
  assert.equal(googleTileUrl(imagery, { x: 9, y: 5 }, 4), "/tiles/4/9/5.png");
  assert.equal(googleTileUrl(imagery, { x: -7, y: 5 }, 4), "/tiles/4/9/5.png");
  assert.equal(googleTileUrl(imagery, { x: 3, y: 5 }, 4), null);
  assert.equal(googleTileUrl(imagery, { x: 9, y: -1 }, 4), null);
});
