# Web weather monitoring implementation plan

The first web increment uses the dashboard's device location and lets the user enable monitoring for that location and two fixed places. Use the existing weather endpoints and preserve source-specific freshness. Poll while the web client is open, retain settings locally, and show confirmed severity changes. Keep delivery after closing the browser as a separate backend and push integration.

- [x] Test rising severity, stale data, and confirmed recovery with synthetic feed responses.
- [x] Implement source-specific transitions and wire the dashboard panel to location and radius selection.
- [x] Verify the web build, web tests, and standard repository checks.
