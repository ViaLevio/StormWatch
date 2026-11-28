# Open-Meteo feasibility

The free forecast endpoint responded anonymously with 24 hourly entries for the
fixed Sofia coordinates. It reported temperature in °C, precipitation in mm,
visibility in m and WMO weather codes. The upstream hourly precipitation is an
accumulation. Agent 3 should preserve the accumulation interval before exposing
an equivalent hourly rate. Forecast visibility is model output.

The free hosted service is for non-commercial use and advertises 10,000 daily
calls. Check hourly and minute limits when setting ingestion budgets. Attribution
is required by the data license. Commercial hosting requires an appropriate
subscription or a separate setup. Map timeouts, malformed payloads and rate
limits to typed provider failures. This probe did not exercise throttling.
[Open-Meteo API and terms](https://open-meteo.com/)
