import summaryFixture from "../../../contracts/examples/weather-summary.json";
import warningsFixture from "../../../contracts/examples/warnings.geojson?raw";
import { coversDemo, emptySummary, emptyWarnings, getApiWeather, type Location, type Summary, type Warnings } from "./weather";

export const apiMode = import.meta.env.VITE_STORMWATCH_MODE === "api";
const demo = { summary: summaryFixture as Summary, warnings: JSON.parse(warningsFixture) as Warnings };

export async function getWeather(location: Location, radius: number, signal: AbortSignal) {
  if (apiMode) return getApiWeather(location, radius, signal);
  return coversDemo(location) ? demo : { summary: emptySummary, warnings: emptyWarnings };
}
