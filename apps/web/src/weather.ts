import type { FeatureCollection, Geometry } from "geojson";

export interface Location {
  latitude: number;
  longitude: number;
  name?: string;
}

export interface Source {
  provider: string;
  product: string;
  retrievedAt: string;
  attribution: string;
  sourceUrl?: string | null;
}

export interface Conditions {
  temperatureC?: number | null;
  visibilityM?: number | null;
  precipitationMmPerHour?: number | null;
  windSpeedKmPerHour?: number | null;
  source: Source;
}

export interface Hazard {
  temperatureKind?: "HEAT" | "COLD" | null;
  id: string;
  type: string;
  status: string;
  severity: string;
  origin: "OFFICIAL" | "APP_GENERATED";
  startsAt: string;
  issuedAt?: string;
  endsAt?: string | null;
  geometry: Geometry;
  source: Source;
  issuer?: string;
  authoritySeverity?: string;
  visibilityM?: number | null;
  description?: string | null;
}

export interface Summary {
  stale: boolean;
  partial: boolean;
  current: { stale: boolean; observation: (Conditions & { observedAt: string }) | null };
  forecast: { forecasts: (Conditions & { validAt: string })[] };
  hazards: Hazards;
}

export interface Hazards {
  hazards: Hazard[];
  partial?: boolean;
  stale?: boolean;
  nextOffset?: number | null;
}

export interface Warnings {
  partial: boolean;
  stale: boolean;
  features: { properties: Hazard }[];
}

export const SOFIA: Location = { latitude: 42.6977, longitude: 23.3219, name: "Sofia" };

export function coversDemo({ latitude, longitude }: Location): boolean {
  return latitude >= 42.5 && latitude <= 42.9 && longitude >= 23.1 && longitude <= 23.6;
}

export function weatherQueries({ latitude, longitude }: Location, radius: number) {
  return new URLSearchParams({ latitude: String(latitude), longitude: String(longitude), radiusKm: String(radius) });
}

export function hazardTitle(type: string): string {
  const name = type.toLowerCase().replaceAll("_", " ");
  return name[0].toUpperCase() + name.slice(1);
}

export const hazardTypes = {
  HEAVY_RAIN: "Heavy rain",
  STRONG_WIND: "Wind",
  SNOW: "Snow and ice",
  HEAT_WARNING: "Extreme heat",
  COLD_WARNING: "Extreme cold",
  EXTREME_TEMPERATURE: "Extreme temperature (unspecified)",
  THUNDERSTORM: "Thunderstorms",
  FLOOD: "Flooding",
  HAIL: "Hail",
  FOG: "Fog",
  OTHER: "Other hazards",
};

export const hazardLevels = {
  MODERATE: "#ecc631",
  HIGH: "#f98020",
  CRITICAL: "#e42e36",
};

function severityRank(severity: unknown): number {
  switch (severity) {
    case "CRITICAL": return 3;
    case "HIGH": return 2;
    case "MODERATE": return 1;
    default: return 0;
  }
}

function hazardRank(severity: unknown, origin: unknown): number {
  return severityRank(severity) * 2 + Number(origin === "OFFICIAL");
}

export function selectMapHazard(
  hits: readonly Record<string, unknown>[], visibleIds?: ReadonlySet<string>,
): string | undefined {
  let bestId: string | undefined;
  let bestRank = -1;
  for (const { id, severity, origin } of hits) {
    if (typeof id !== "string" || !id || (visibleIds && !visibleIds.has(id))) continue;
    const rank = hazardRank(severity, origin);
    if (!bestId || rank > bestRank || (rank === bestRank && id < bestId)) {
      bestId = id;
      bestRank = rank;
    }
  }
  return bestId;
}

export function hazardDisplayType(hazard: Hazard): keyof typeof hazardTypes {
  if (hazard.type === "EXTREME_TEMPERATURE") {
    if (hazard.temperatureKind === "HEAT") return "HEAT_WARNING";
    if (hazard.temperatureKind === "COLD") return "COLD_WARNING";
  }
  return Object.hasOwn(hazardTypes, hazard.type) ? hazard.type as keyof typeof hazardTypes : "OTHER";
}

export function mapFeatures(
  hazards: Hazard[], showHazards: boolean, showWarnings: boolean, types?: ReadonlySet<string>,
  severities?: ReadonlySet<string>,
): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: hazards
      .filter((hazard) => hazard.status !== "EXPIRED" && hazard.status !== "CANCELLED")
      .filter((hazard) => hazard.origin === "OFFICIAL" ? showWarnings : showHazards)
      .filter((hazard) => !types || types.has(hazardDisplayType(hazard)))
      .filter((hazard) => !severities || severities.has(hazard.severity))
      .map((hazard) => ({
        type: "Feature",
        geometry: hazard.geometry,
        properties: {
          id: hazard.id, origin: hazard.origin, severity: hazard.severity,
          rank: hazardRank(hazard.severity, hazard.origin),
        },
      })),
  };
}

export function displayTime(timestamp: string): string {
  return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", hour: "2-digit", minute: "2-digit" })
    .format(new Date(timestamp)) + " UTC";
}

export function displayEventTime(timestamp: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    timeZone: "UTC", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  }).format(new Date(timestamp)) + " UTC";
}

export const emptySummary: Summary = {
  stale: false, partial: false, current: { stale: false, observation: null },
  forecast: { forecasts: [] }, hazards: { hazards: [] },
};
export const emptyWarnings: Warnings = { stale: false, partial: false, features: [] };

export async function getApiWeather(
  location: Location, radius: number, signal: AbortSignal, request: typeof fetch = fetch,
) {
  const query = weatherQueries(location, radius);
  const [summary, risk] = await Promise.allSettled([
    readJson<Summary>(request, `/api/v1/weather/summary?${query}`, signal),
    loadRisk(query, signal, request),
  ]);
  const { warnings, hazards } = risk.status === "fulfilled" ? risk.value : {};
  if (summary.status === "rejected" && !warnings && !hazards) {
    throw new Error("Weather data is unavailable");
  }
  return {
    summary: summary.status === "fulfilled" ? summary.value : { ...emptySummary, partial: true },
    warnings: warnings ?? { ...emptyWarnings, partial: true },
    hazards: hazards ?? { ...(summary.status === "fulfilled" ? summary.value.hazards : emptySummary.hazards), partial: true },
  };
}

export async function readApiRisk(location: Location, radius: number, signal: AbortSignal) {
  const { warnings, hazards } = await loadRisk(weatherQueries(location, radius), signal, fetch);
  return {
    warnings: warnings ?? { ...emptyWarnings, partial: true },
    hazards: hazards ?? { hazards: [], partial: true },
  };
}

async function loadRisk(query: URLSearchParams, signal: AbortSignal, request: typeof fetch) {
  const [warnings, hazards] = await Promise.allSettled([
    readJson<Warnings>(request, `/api/v1/weather/warnings?${query}`, signal),
    readHazards(request, query, signal),
  ]);
  return {
    warnings: warnings.status === "fulfilled" ? warnings.value : undefined,
    hazards: hazards.status === "fulfilled" ? hazards.value : undefined,
  };
}

async function readHazards(request: typeof fetch, query: URLSearchParams, signal: AbortSignal): Promise<Hazards> {
  const url = `/api/v1/weather/hazards?${query}&limit=100`;
  const result = await readJson<Hazards>(request, url, signal);
  let offset = 0;
  let nextOffset = result.nextOffset;
  while (nextOffset != null) {
    if (!Number.isInteger(nextOffset) || nextOffset <= offset || nextOffset > 10_000) {
      return { ...result, partial: true };
    }
    offset = nextOffset;
    try {
      const page = await readJson<Hazards>(request, `${url}&offset=${offset}`, signal);
      result.hazards.push(...page.hazards);
      result.partial ||= page.partial;
      result.stale ||= page.stale;
      nextOffset = page.nextOffset;
    } catch {
      return { ...result, partial: true };
    }
  }
  delete result.nextOffset;
  return result;
}

async function readJson<Result>(request: typeof fetch, url: string, signal: AbortSignal): Promise<Result> {
  const response = await request(url, { signal });
  if (!response.ok) throw new Error("Weather endpoint unavailable");
  return response.json();
}

export function getDeviceLocation(
  geolocation: Pick<Geolocation, "getCurrentPosition">,
): Promise<Location> {
  return new Promise((resolve, reject) => {
    geolocation.getCurrentPosition(
      ({ coords }) => resolve({
        latitude: Number(coords.latitude.toFixed(4)),
        longitude: Number(coords.longitude.toFixed(4)),
        name: "Your location",
      }),
      reject,
      { timeout: 8000, maximumAge: 60000 },
    );
  });
}
