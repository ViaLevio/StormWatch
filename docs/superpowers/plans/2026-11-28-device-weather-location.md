# Device-first web weather

- Request the browser location at startup. Until the user grants access or
  selects a map point, show a regional overview without requesting weather
  for a city. Retain manual selection when location access is denied.
- Add an opt-in runtime mode that supplies normalized Open-Meteo forecasts
  for the selected point. Keep the deterministic demo as an explicit option.
  Report observations and official layers as unavailable in the forecast-only
  mode.
- Test location rounding, out-of-Sofia API results, coverage errors, and
  permission fallback. Verify the local web client with simulated locations.
