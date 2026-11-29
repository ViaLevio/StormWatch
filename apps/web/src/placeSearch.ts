import type { Location } from "./weather";

const coordinatePart = /^([+-]?(?:\d+(?:\.\d*)?|\.\d+))\s*°?\s*([NSEW])?$/i;

function coordinateValue(part: string, axis: "latitude" | "longitude"): number | null {
  const match = coordinatePart.exec(part);
  if (!match) return null;
  const [, value, suffix] = match;
  if (!suffix) return Number(value);
  const direction = suffix.toUpperCase();
  const allowed = axis === "latitude" ? "NS" : "EW";
  if (!allowed.includes(direction) || /^[+-]/.test(value)) return null;
  return Number(value) * (direction === "S" || direction === "W" ? -1 : 1);
}

function coordinates(latitude: unknown, longitude: unknown): Location | null {
  if (typeof latitude !== "number" || typeof longitude !== "number" ||
      !Number.isFinite(latitude) || !Number.isFinite(longitude) ||
      Math.abs(latitude) > 90 || Math.abs(longitude) > 180) return null;
  return { latitude: Number(latitude.toFixed(4)), longitude: Number(longitude.toFixed(4)) };
}

export function parseCoordinates(input: string): Location | null {
  const fields = input.split(",").map((part) => part.trim());
  if (fields.length !== 2) return null;
  return coordinates(coordinateValue(fields[0], "latitude"), coordinateValue(fields[1], "longitude"));
}

export async function searchPlaces(query: string, signal: AbortSignal, request: typeof fetch = fetch): Promise<Location[]> {
  const url = new URL("https://geocoding-api.open-meteo.com/v1/search");
  url.search = new URLSearchParams({ name: query, count: "6", language: "en" }).toString();
  const response = await request(url, { signal, credentials: "omit", referrerPolicy: "no-referrer" });
  if (!response.ok) throw new Error("Place search unavailable");
  const payload: { results?: unknown } = await response.json();
  if (!Array.isArray(payload.results)) return [];
  return payload.results.slice(0, 6).flatMap((result) => {
    if (!result || typeof result.name !== "string" || !result.name.trim()) return [];
    const point = coordinates(result.latitude, result.longitude);
    if (!point) return [];
    const names = [result.name, result.admin1, result.country]
      .filter((value): value is string => typeof value === "string" && Boolean(value.trim()));
    return [{ ...point, name: [...new Set(names)].join(", ") }];
  });
}
