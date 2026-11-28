import type { RasterOverlay } from "./imagery";

export function googleTileUrl(frame: RasterOverlay, tile: { x: number; y: number }, zoom: number): string | null {
  const width = 2 ** zoom;
  if (tile.y < 0 || tile.y >= width) return null;
  const x = ((tile.x % width) + width) % width;
  const longitude = (column: number) => column / width * 360 - 180;
  const latitude = (row: number) => Math.atan(Math.sinh(Math.PI * (1 - 2 * row / width))) * 180 / Math.PI;
  const [west, south, east, north] = frame.bounds;
  if (longitude(x + 1) <= west || longitude(x) >= east ||
      latitude(tile.y) <= south || latitude(tile.y + 1) >= north) return null;
  return frame.url.replaceAll("{z}", String(zoom)).replaceAll("{x}", String(x)).replaceAll("{y}", String(tile.y));
}
