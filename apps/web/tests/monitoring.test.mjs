import assert from "node:assert/strict";
import test from "node:test";
import { evaluateRisk } from "../src/monitoring.ts";

const now = Date.parse("2026-11-29T12:00:00Z");
const storm = {
  id: "wind", type: "STRONG_WIND", severity: "HIGH", status: "ACTIVE", origin: "APP_GENERATED",
  startsAt: "2026-11-29T13:00:00Z", endsAt: "2026-11-29T16:00:00Z",
};
const fresh = { hazards: [], partial: false, stale: false };

test("raises risk immediately and requires two fresh checks to clear it", () => {
  let result = evaluateRisk({}, { ...fresh, hazards: [storm] }, now);
  assert.equal(result.entries.STRONG_WIND.hazard.severity, "HIGH");
  assert.deepEqual(result.escalations, [storm]);
  result = evaluateRisk(result.entries, { ...fresh, hazards: [storm] }, now);
  assert.deepEqual(result.escalations, []);
  result = evaluateRisk(result.entries, fresh, now);
  assert.equal(result.entries.STRONG_WIND.hazard.severity, "HIGH");
  result = evaluateRisk(result.entries, { ...fresh, stale: true }, now);
  assert.equal(result.entries.STRONG_WIND.hazard.severity, "HIGH");
  result = evaluateRisk(result.entries, fresh, now);
  assert.equal(result.entries.STRONG_WIND.hazard.severity, "HIGH");
  assert.deepEqual(evaluateRisk(result.entries, fresh, now).entries, {});
});

test("ignores cancelled, ended, and out-of-window hazards", () => {
  const hazards = [
    { ...storm, status: "CANCELLED" },
    { ...storm, endsAt: "2026-11-29T11:00:00Z" },
    { ...storm, startsAt: "2026-11-30T14:00:00Z", endsAt: null },
  ];
  assert.deepEqual(evaluateRisk({}, { ...fresh, hazards }, now).entries, {});
});
