import type { FeatureCollection, Position } from "geojson";
import type { Location } from "./weather";

export interface CandidateRoute {
  distance: number;
  duration: number;
  geometry: { type: "LineString"; coordinates: Position[] };
  arrivalAt: string;
  weather: "severe" | "no-severe-found" | "unknown";
  warning?: string | null;
  encounterAt?: string | null;
}

export interface TripResult {
  routes: CandidateRoute[];
  suggestedIndex: number | null;
}

export async function planTrip(origin: Location, destination: Location, departure: string, signal: AbortSignal): Promise<TripResult> {
  const point = ({ latitude, longitude }: Location) => ({ latitude, longitude });
  const response = await fetch("/api/v1/routes/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ origin: point(origin), destination: point(destination),
      departureAt: departure ? new Date(departure).toISOString() : null }),
    signal,
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    if (problem.code === "ROUTING_DISABLED") throw new Error("The route provider is not configured.");
    if (response.status === 422) throw new Error(problem.message ?? "Check your trip points and departure time.");
    throw new Error("Routing is temporarily unavailable.");
  }
  return response.json();
}

export function tripBounds(routes: CandidateRoute[]) {
  if (!routes.length) return undefined;
  const bounds = { west: 180, south: 90, east: -180, north: -90 };
  for (const route of routes) {
    for (const [lon, lat] of route.geometry.coordinates) {
      bounds.west = Math.min(bounds.west, lon);
      bounds.east = Math.max(bounds.east, lon);
      bounds.south = Math.min(bounds.south, lat);
      bounds.north = Math.max(bounds.north, lat);
    }
  }
  return bounds;
}

export function tripFeatures(origin?: Location, destination?: Location, routes: CandidateRoute[] = [], selected = 0): FeatureCollection {
  const features: FeatureCollection["features"] = routes.map((route, index) => ({
    type: "Feature", properties: { trip: "route", color: index === selected ? "#2878de" : "#8192a6",
      active: index === selected },
    geometry: route.geometry,
  }));
  features.sort((a, b) => Number(Boolean(a.properties?.active)) - Number(Boolean(b.properties?.active)));
  for (const [point, color] of [[origin, "#2878de"], [destination, "#8b43c6"]] as const) {
    if (point) features.push({ type: "Feature", properties: { trip: "pin", color },
      geometry: { type: "Point", coordinates: [point.longitude, point.latitude] } });
  }
  return { type: "FeatureCollection", features };
}
