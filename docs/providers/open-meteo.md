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

## C2 forecast adapter

`OpenMeteoForecastProvider` implements the existing asynchronous
`ForecastProvider` protocol. Agent 1 can construct it with a shared
`httpx.AsyncClient` at the A5 composition boundary. The caller owns the
client lifecycle and outbound HTTP logging policy. Import the adapter from
`stormwatch.providers.open_meteo.adapter`. Redact query coordinates
if HTTP request logging is enabled. The adapter constructs each request without
inheriting default client credentials, cookies, or query parameters.

The adapter takes a WGS84 `(longitude, latitude)` point and an offset-aware
time window. It requests hourly UTC timestamps inside the inclusive window,
up to 384 slots. It validates the returned units, aligned series and UTC
offset before producing v1 `Forecast` objects.

- Temperature is in °C, wind speed is in km/h, and model-derived visibility is in meters.
- The provider's total precipitation in mm covers the preceding hour.
  `precipitationMmPerHour` is the equivalent mean rate over that one-hour interval.
- Missing values stay null. A window with no usable returned sample raises
  `ProviderCoverageUnavailable`. A partial window retains the available hours.
  The A5 service should compare returned slots with the requested UTC window
  and flag partial availability when hours are missing.
- Source attribution and retrieval time are populated. The standard response
  does not supply a model initialization time or observation timestamp for
  this series, so those fields remain unset.

The adapter makes one bounded request, asks for identity encoding, caps the body at 512 KiB,
and classifies transport, authentication, rate-limit, and invalid-response
failures. For HTTP 429 it exposes a valid `Retry-After` delay to the caller.
Retries and request budgets belong to the scheduler or service layer.

The adapter uses the public non-commercial host. Deployments requiring
commercial use need an appropriate Open-Meteo plan or an approved self-hosted
instance. Display attribution and link to Open-Meteo where the forecast is used.
[Forecast variables and time-window parameters](https://open-meteo.com/en/docs) ·
[Terms and attribution](https://open-meteo.com/en/terms)

On 28 November 2026 the opt-in Sofia smoke test returned the three requested
UTC forecast hours. Normal CI uses a synthetic provider-shaped response.
Run the one live request explicitly when checking the upstream contract:

```sh
STORMWATCH_TEST_OPEN_METEO_LIVE=1 uv run --project backend pytest backend/tests/providers/test_open_meteo.py -k live_sofia
```
