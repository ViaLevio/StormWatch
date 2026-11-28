import layersFixture from "../../../contracts/examples/weather-layers.json";
import summaryFixture from "../../../contracts/examples/weather-summary.json";
import warningsFixture from "../../../contracts/examples/warnings.geojson?raw";
import { coversDemo, emptySummary, emptyWarnings, getApiWeather, type Location, type Summary, type Warnings } from "./weather";

import { emptyCatalog, getApiLayers, type LayerCatalog } from "./imagery";

export const apiMode = import.meta.env.VITE_STORMWATCH_MODE === "api";
const summary = summaryFixture as Summary;
const demo = { summary, warnings: JSON.parse(warningsFixture) as Warnings, hazards: summary.hazards };

export async function getWeather(location: Location, radius: number, signal: AbortSignal) {
  if (apiMode) return getApiWeather(location, radius, signal);
  return coversDemo(location) ? demo : { summary: emptySummary, warnings: emptyWarnings, hazards: emptySummary.hazards };
}

export async function getLayers(location: Location, signal: AbortSignal): Promise<LayerCatalog> {
  if (apiMode) return getApiLayers(location, signal);
  return coversDemo(location) ? layersFixture as LayerCatalog : emptyCatalog;
}
