# Weather Hazard Map Implementation Plan

> **For agentic workers:** Use subagent-driven development or inline execution to implement each task.

**Goal** Show Bulgarian official warning areas and nearby 24-hour forecast risk with selectable map filters.

**Architecture** Reuse the warning and hazard response contracts. The live service exposes each feed independently so a failure does not suppress weather or the other overlay. The web map filters both overlays and uses severity to shade polygons.

**Tech stack** FastAPI, HTTPX, React, MapLibre, GeoJSON.

- [x] Build a Bulgarian MeteoAlarm adapter that joins NUTS3 warning codes to official district boundaries. Verify missing geometry, expired alerts and valid empty responses separately.
- [x] Build an Open-Meteo grid adapter for heavy rain, wind gusts, snowfall and extreme heat over the next 24 hours. Verify geometry, thresholds and missing inputs with fixture transport.
- [x] Add hazard-type and source filters to the web map. Use solid outlines for official warnings and dashed outlines for forecast risk. Verify polygon interactions and mobile layout.
- [x] Wire the live adapters into the existing API. Verify that point forecasts, official warnings and risk areas can load independently.
