import type { FeatureCollection, Position } from "geojson";
import type { Location } from "./weather";

export interface CrashHotspot {
  position: Position;
  accidents: number;
  fatalities: number;
  injuries: number;
  latestAt: string;
}

export interface CrashHistory {
  periodStart: string;
  periodEnd: string;
  corridorMeters: number;
  cellMeters: number;
  minimumAccidents: number;
  source: { provider: string; attribution: string; sourceUrl?: string | null; licenseId?: string | null };
}

export interface CandidateRoute {
  distance: number;
  duration: number;
  geometry: { type: "LineString"; coordinates: Position[] };
  arrivalAt: string;
  weather: "severe" | "no-severe-found" | "unknown";
  warning?: string | null;
  encounterAt?: string | null;
  /** Absent or null means the crash history is unknown. An empty list means none were found. */
  crashHotspots?: CrashHotspot[] | null;
}

export interface TripResult {
  routes: CandidateRoute[];
  suggestedIndex: number | null;
  crashHistory?: CrashHistory | null;
}

const monthYear = new Intl.DateTimeFormat("en", { month: "short", year: "numeric" });

function count(value: number, singular: string, plural = `${singular}s`) {
  return `${value} ${value === 1 ? singular : plural}`;
}

/**
 * One line about the historical crashes on a route. Unknown history is never reported as
 * "no crashes", because an unloaded or stale feed must not read as safe.
 */
export function crashSummary(route: CandidateRoute, history?: CrashHistory | null): string {
  const hotspots = route.crashHotspots;
  if (!history || !hotspots) return "Crash history is not available for this route.";
  const since = monthYear.format(new Date(history.periodStart));
  if (!hotspots.length) return `No crash concentrations found on this route since ${since}.`;
  const crashes = hotspots.reduce((total, spot) => total + spot.accidents, 0);
  const fatalities = hotspots.reduce((total, spot) => total + spot.fatalities, 0);
  const injuries = hotspots.reduce((total, spot) => total + spot.injuries, 0);
  return `${count(hotspots.length, "crash concentration")} since ${since}: ${count(crashes, "crash", "crashes")}, `
    + `${count(fatalities, "death")}, ${count(injuries, "injury", "injuries")}.`;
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
  for (const spot of routes[selected]?.crashHotspots ?? []) {
    features.push({ type: "Feature", properties: { trip: "hotspot", accidents: spot.accidents,
      color: spot.fatalities > 0 ? "#d6334a" : "#f0a030" },
    geometry: { type: "Point", coordinates: spot.position } });
  }
  for (const [point, color] of [[origin, "#2878de"], [destination, "#8b43c6"]] as const) {
    if (point) features.push({ type: "Feature", properties: { trip: "pin", color },
      geometry: { type: "Point", coordinates: [point.longitude, point.latitude] } });
  }
  return { type: "FeatureCollection", features };
}
