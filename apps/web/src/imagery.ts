import type { Location, Source } from "./weather";

type Bounds = [west: number, south: number, east: number, north: number];

export interface ImageryFrame {
  id: string;
  format: "RASTER" | "VECTOR";
  crs: "EPSG:3857" | "EPSG:4326";
  bbox: Bounds;
  tileUrlTemplate?: string | null;
  observedAt?: string | null;
  validAt?: string | null;
  expiresAt?: string | null;
  stale: boolean;
  source: Source;
}

export interface ImageryLayer {
  id: string;
  type: "SATELLITE" | "RADAR" | "FORECAST" | "WARNING" | "VISIBILITY";
  title: string;
  frames: ImageryFrame[];
  attribution: string;
}

export interface LayerCatalog {
  layers: ImageryLayer[];
  stale: boolean;
  partial: boolean;
  unavailableSources?: string[];
}

export type RasterFrame =
  | { status: "ready"; url: string; bounds: Bounds }
  | { status: "placeholder" | "expired" | "unsupported" | "uncovered" };

export interface RasterOverlay {
  maxZoom?: number;
  url: string;
  bounds: Bounds;
  attribution: string;
}

export const emptyCatalog: LayerCatalog = { layers: [], stale: false, partial: false };

export async function getApiLayers(
  { latitude, longitude }: Location,
  signal: AbortSignal,
  request: typeof fetch = fetch,
): Promise<LayerCatalog> {
  const query = new URLSearchParams({ latitude: String(latitude), longitude: String(longitude) });
  const response = await request(`/api/v1/weather/layers?${query}`, { signal });
  if (!response.ok) throw new Error("Layer catalog is unavailable");
  return response.json();
}

export function imageryLayers(catalog: Pick<LayerCatalog, "layers">) {
  return catalog.layers.filter((layer) => layer.type === "SATELLITE" || layer.type === "RADAR");
}

export function framesInOrder(layer: ImageryLayer) {
  return layer.frames
    .map((frame) => ({ frame, time: Date.parse(frame.observedAt ?? frame.validAt ?? "") }))
    .filter(({ time }) => Number.isFinite(time))
    .sort((first, second) => first.time - second.time);
}

export function rasterFrame(frame: ImageryFrame, point: Location, now: number): RasterFrame {
  const deadline = frame.expiresAt ? Date.parse(frame.expiresAt) : null;
  if (deadline !== null && (!Number.isFinite(deadline) || deadline <= now)) {
    return { status: "expired" };
  }
  const url = frame.tileUrlTemplate;
  if (frame.format !== "RASTER" || frame.crs !== "EPSG:3857" || !url) {
    return { status: "unsupported" };
  }
  const parsed = parseRasterUrl(url);
  if (!parsed) return { status: "unsupported" };
  if (parsed.hostname.endsWith(".invalid")) return { status: "placeholder" };

  const [west, south, east, north] = frame.bbox;
  if (!frame.bbox.every(Number.isFinite) || west < -180 || east > 180 ||
      south < -90 || north > 90 || west >= east || south >= north) {
    return { status: "unsupported" };
  }
  if (point.longitude < west || point.longitude > east || point.latitude < south || point.latitude > north) {
    return { status: "uncovered" };
  }
  return { status: "ready", url, bounds: frame.bbox };
}

function parseRasterUrl(url: string): URL | null {
  if (url !== url.trim() || /[\s\\]/.test(url)) return null;
  if (!["{z}", "{x}", "{y}"].every((token) => url.includes(token))) return null;
  try {
    if (url.startsWith("/") && !url.startsWith("//")) {
      return new URL(url, "https://stormwatch.local");
    }
    const parsed = new URL(url);
    if (parsed.protocol === "https:" && !parsed.username && !parsed.password) return parsed;
  } catch {
    return null;
  }
  return null;
}

export function frameTime(time: number): string {
  const label = new Intl.DateTimeFormat("en-GB", {
    timeZone: "UTC", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit",
  }).format(time);
  return `${label} UTC`;
}

export const satelliteMetricsMaxAgeMs = 48 * 60 * 60 * 1000;

export function isRecentSatelliteCapture(capturedAt: string, now: number): boolean {
  const age = now - Date.parse(capturedAt);
  return age >= 0 && age < satelliteMetricsMaxAgeMs;
}
