# Agent 3 Open-Meteo forecast adapter

Implement the first C2 adapter against the existing `ForecastProvider`
protocol. Keep deployment wiring and the shared API contract with Agent 1.

1. Add a synthetic Open-Meteo-shaped hourly response and offline contract tests
   covering UTC windows, metric units, nullable values, provenance, and
   classified provider failures.
2. Implement a bounded HTTPX adapter and a normalizer that validates hourly
   series before producing shared `Forecast` models. Preserve the provider's
   previous-hour precipitation accumulation as a one-hour mean rate.
3. Run the offline suite and one opt-in Sofia probe. Document the adapter's
   supported fields, usage terms, and the composition handoff.
