# StormWatch Web

The browser requests device location on startup. Until the user grants access
or selects a map point, the map shows a regional overview. The location used
for weather is rounded to four decimal places. Geolocation requires localhost
or HTTPS and browser permission.

## Test forecasts for your location

Start the local backend with the opt-in Open-Meteo forecast mode, then use API
mode in the web client:

```sh
STORMWATCH_LIVE_FORECASTS=1 docker compose -f infrastructure/compose.yaml up -d --build --wait backend
npm --prefix apps/web ci
VITE_STORMWATCH_MODE=api npm --prefix apps/web run dev
```

The development proxy uses `STORMWATCH_API_TARGET` when set and defaults to
`http://127.0.0.1:8000`. Production API mode expects a same-origin reverse proxy
for `/api/v1`. In local live-forecast mode, selected coordinates are sent
through the backend to Open-Meteo. Current observations, hazards, official
warnings, and weather imagery are unavailable in this mode.

## Google Maps basemap

Enable **Maps JavaScript API** in a Google Cloud project. Create a browser key
restricted to the Maps JavaScript API and to your app's website origins. For
local testing, include the origin you use, such as `http://127.0.0.1:5181/*`.
Put the key in the ignored `apps/web/.env.local` file and restart Vite or rebuild
the production web bundle:

```dotenv
VITE_GOOGLE_MAPS_API_KEY=your_restricted_browser_key
```

Google Maps renders the basemap, location marker, weather polygons and imagery.
Open-Meteo and MeteoAlarm still provide weather data. The browser key is visible
to users by design. Use website and API restrictions to control its use.
Without a configured key, or if Google Maps cannot load, the web app uses
OpenFreeMap's Positron style through MapLibre GL JS.
[Google Maps JavaScript API key setup](https://developers.google.com/maps/documentation/javascript/get-api-key)

## Offline demo

Run `npm --prefix apps/web run dev` without the API mode setting. Select
**Sofia demo** for the shared sample forecast, hazards, and warnings. Select
Radar or Satellite to browse dated frames. The bundled catalog's tile URLs
are placeholders, so those frames show metadata and an unavailable message.

```sh
npm --prefix apps/web test
npm --prefix apps/web run build
```

Both basemaps require an internet connection for tiles. The OpenFreeMap renderer
also requires WebGL. [OpenFreeMap usage and attribution](https://openfreemap.org/quick_start/)
