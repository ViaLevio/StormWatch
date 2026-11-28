import type { FeatureCollection, Position } from "geojson";
import type { Location } from "./weather";

export const demoOrigin = { latitude: 42.6977, longitude: 23.3219, name: "Sofia" };
export const demoDestination = { latitude: 42.1354, longitude: 24.7453, name: "Plovdiv" };
export const demoDeparture = "2026-11-28T12:00";
const demoRoutes = [
  { id: "direct", name: "Direct example", minutes: 105, km: 145, path: [
    [23.3219, 42.6977], [23.67, 42.45], [24.12, 42.34], [24.48, 42.20], [24.7453, 42.1354],
  ] },
  { id: "south", name: "Southern example", minutes: 122, km: 166, path: [
    [23.3219, 42.6977], [23.63, 42.27], [24.0, 42.07], [24.44, 42.02], [24.7453, 42.1354],
  ] },
];

const warning = { west: 23.96, east: 24.28, south: 42.23, north: 42.47 };
const warningStart = Date.parse("2026-11-28T12:30Z");
const warningEnd = Date.parse("2026-11-28T13:10Z");
const coverageStart = Date.parse("2026-11-28T09:00Z");
const coverageEnd = Date.parse("2026-11-28T17:00Z");

function crossing([x, y]: Position, [endX, endY]: Position) {
  let enter = 0;
  let exit = 1;
  for (const [value, delta, min, max] of [
    [x, endX - x, warning.west, warning.east],
    [y, endY - y, warning.south, warning.north],
  ]) {
    if (delta === 0) {
      if (value < min || value > max) return null;
    } else {
      const a = (min - value) / delta;
      const b = (max - value) / delta;
      enter = Math.max(enter, Math.min(a, b));
      exit = Math.min(exit, Math.max(a, b));
      if (enter > exit) return null;
    }
  }
  return { enter, exit };
}

export function demoComparison(departure: string) {
  const start = Date.parse(departure + "Z");
  if (!Number.isFinite(start)) return [];
  return demoRoutes.map((route) => {
    const duration = route.minutes * 60_000;
    const arrival = start + duration;
    const segments = route.path.slice(1).map((end, index) => {
      const from = route.path[index];
      return { length: Math.hypot((end[0] - from[0]) * .74, end[1] - from[1]),
        intersection: crossing(from, end) };
    });
    const total = segments.reduce((sum, segment) => sum + segment.length, 0);
    let distance = 0;
    let encounter: number | null = null;
    for (const { length, intersection } of segments) {
      if (intersection) {
        const enters = start + (distance + intersection.enter * length) / total * duration;
        const exits = start + (distance + intersection.exit * length) / total * duration;
        if (enters < warningEnd && exits > warningStart && encounter === null) {
          encounter = Math.max(enters, warningStart);
        }
      }
      distance += length;
    }
    const weather = start < coverageStart || arrival > coverageEnd
      ? "unknown" : encounter === null ? "no-overlap" : "warning";
    return { ...route, arrival, weather, encounter };
  });
}

export function googleDirectionsUrl(destination: Location, origin?: Location) {
  const params = new URLSearchParams({ api: "1",
    destination: `${destination.latitude},${destination.longitude}`, travelmode: "driving" });
  if (origin) params.set("origin", `${origin.latitude},${origin.longitude}`);
  else params.set("dir_action", "navigate");
  return `https://www.google.com/maps/dir/?${params}`;
}

export function tripFeatures(origin?: Location, destination?: Location, demo = false): FeatureCollection {
  const features: FeatureCollection["features"] = [];
  if (demo) {
    features.push({
      type: "Feature", properties: { trip: "demo-warning", color: "#e78a36" },
      geometry: { type: "Polygon", coordinates: [[
        [warning.west, warning.south], [warning.east, warning.south],
        [warning.east, warning.north], [warning.west, warning.north], [warning.west, warning.south],
      ]] },
    });
    for (const route of demoRoutes) {
      features.push({ type: "Feature", properties: { trip: "route", color: route.id === "direct" ? "#2878de" : "#158575" },
        geometry: { type: "LineString", coordinates: route.path } });
    }
  }
  for (const [point, color] of [[origin, "#2878de"], [destination, "#8b43c6"]] as const) {
    if (point) features.push({ type: "Feature", properties: { trip: "pin", color },
      geometry: { type: "Point", coordinates: [point.longitude, point.latitude] } });
  }
  return { type: "FeatureCollection", features };
}
