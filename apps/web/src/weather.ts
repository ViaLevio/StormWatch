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
}

export interface Conditions {
  temperatureC?: number | null;
  visibilityM?: number | null;
  precipitationMmPerHour?: number | null;
  windSpeedKmPerHour?: number | null;
  source: Source;
}

export interface Hazard {
  id: string;
  type: string;
  status: string;
  severity: string;
  origin: "OFFICIAL" | "APP_GENERATED";
  startsAt: string;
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
  hazards: { hazards: Hazard[]; partial?: boolean };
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

export function mapFeatures(hazards: Hazard[], showHazards: boolean, showWarnings: boolean): FeatureCollection {
  return {
    type: "FeatureCollection",
    features: hazards
      .filter((hazard) => hazard.status !== "EXPIRED" && hazard.status !== "CANCELLED")
      .filter((hazard) => hazard.origin === "OFFICIAL" ? showWarnings : showHazards)
      .map((hazard) => ({
        type: "Feature",
        geometry: hazard.geometry,
        properties: { id: hazard.id, origin: hazard.origin, severity: hazard.severity },
      })),
  };
}

export function displayTime(timestamp: string): string {
  return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", hour: "2-digit", minute: "2-digit" })
    .format(new Date(timestamp)) + " UTC";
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
  const [summary, warnings] = await Promise.allSettled([
    readJson<Summary>(request, `/api/v1/weather/summary?${query}`, signal),
    readJson<Warnings>(request, `/api/v1/weather/warnings?${query}`, signal),
  ]);
  if (summary.status === "rejected" && warnings.status === "rejected") {
    throw new Error("Weather data is unavailable");
  }
  return {
    summary: summary.status === "fulfilled" ? summary.value : { ...emptySummary, partial: true },
    warnings: warnings.status === "fulfilled" ? warnings.value : { ...emptyWarnings, partial: true },
  };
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
