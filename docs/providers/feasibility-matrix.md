# Provider feasibility

Probes ran on 28 November 2026 with a synthetic Sofia test point or
regional bounding box. They are not part of normal CI. A successful probe
establishes technical access at the time of testing.

| Provider | Live result | Handoff |
| --- | --- | --- |
| [EUMETSAT](eumetsat.md) | Anonymous catalog and timestamped PNG retrieved | Test landmark alignment and confirm permitted distribution and cache terms |
| [Open-Meteo](open-meteo.md) | 24 hourly forecast entries and expected fields returned | Set plan and request budgets, normalize model times and units |
| [MeteoAlarm](meteoalarm.md) | Public collection available, anonymous Bulgaria warning request returned HTTP 401 | Obtain authorized bearer token or approved public distribution route |
| [RainViewer](radar.md) | 13 historical frames and a Sofia-area PNG tile, zero future frames | Confirm deployment terms and area coverage before enabling |
| [Road incidents](road-incidents.md) | National Access Point accident file retrieved (HTTP 200, one DATEX II record, UTF-8 bytes declared as UTF-16) | Confirm licence; traffic.api.bg has no documented feed |
| [Ministry crash history](mvr-crashes.md) | Real two-year CSV downloaded (103,127 rows, 99,007 with usable coordinates), licence CC0 verified | Review the additive trip fields; schedule the daily job and set a per-feed staleness threshold |

Use `uv run --project backend python scripts/probe_providers.py all`, or replace
`all` with a provider name. A blocked or failed provider produces a nonzero exit
code while the remaining probes still run. Each probe has a bounded timeout.
