# Satellite Observations Implementation Plan

**Goal** Show recent Sentinel-2 observations beside the selected location on the StormWatch web map.

**Architecture** A FastAPI endpoint requests a bounded batch of Sentinel-2 L2A scenes for a coarse area from the public Copernicus STAC catalogue. The web panel shows the newest scene and the least cloudy scene in that batch. Thumbnails are whole-scene previews, with attribution and no-data states.

- [x] Test and implement scene validation, selection, and safe preview URLs.
- [x] Connect the provider to a weather endpoint and publish the generated API contract.
- [x] Add the selected-location panel with loading, empty, error, and failed-image states.
- [x] Verify tests, production build, and a live request for a public test location.
