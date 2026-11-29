# StormWatch Web

The browser requests device location on startup. Until the user grants access
or selects a map point, the map shows a regional overview. The location used
for weather is rounded to four decimal places. Geolocation requires localhost
or HTTPS and browser permission.

## Test forecasts for your location

Start the local backend with live forecasts and hazard overlays, then start
the web client in API mode.

```sh
STORMWATCH_LIVE_FORECASTS=1 STORMWATCH_LIVE_HAZARD_MAP=1 \
  docker compose -f infrastructure/compose.yaml up -d --build --wait backend
npm --prefix apps/web ci
VITE_STORMWATCH_MODE=api npm --prefix apps/web run dev
```

The development proxy uses `STORMWATCH_API_TARGET` when set and defaults to
`http://127.0.0.1:8000`. Production API mode expects a same-origin reverse proxy
for `/api/v1`. In local live-forecast mode, selected coordinates are sent
through the backend to Open-Meteo. The hazard map draws forecast risk areas
and official MeteoAlarm warnings where the feeds report hazards within the
selected radius. Use **Map legend** to select sources, hazard types, and
severity levels.

## Satellite observations

In API mode, **Satellite observations** shows the latest Sentinel-2 capture and
the least cloudy of up to eight recent scenes in a 30-day search. The backend
sends an approximate area to the public Copernicus catalogue. The previews and
cloud cover describe whole scenes, and the panel reports missing imagery
independently from the forecast and warning feeds.

For personal or educational previews, `STORMWATCH_LOCAL_RADAR=1` enables
RainViewer's observed precipitation frames in **Radar & satellite**. Only
recent past frames are shown. Weather satellite overlays use a separate feed.

**View detailed image** requests a 512 × 512 true-color crop, roughly 5 km
across, near the preview's capture time. Set `STORMWATCH_SENTINEL_CLIENT_ID`
and `STORMWATCH_SENTINEL_CLIENT_SECRET` in the backend environment to enable
it. Use a Copernicus Data Space OAuth client and keep its credentials outside
the web bundle and Git. Expand a preview to make a processing request.
The detail view also shows scene-classification metrics for the same area
near the capture time. Cloud cover uses observed pixels. The snow or ice
estimate uses clear, classifiable pixels and is withheld when less than
20% of the area is usable.
[Sentinel Hub authentication](https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Overview/Authentication.html)

**Flood observations** displays dated Copernicus EMS Global Flood Monitoring
tiles in API mode. Choose a UTC day and switch between observed flood extent
and the satellite footprint to see where coverage was available.

## Google Maps basemap

The **Trip planner** uses the selected pins to request driving routes from
Valhalla. Configure `STORMWATCH_VALHALLA_URL` on the backend with a Valhalla
server base URL. The localhost preview may use the FOSSGIS public demo for
light testing. Use a dedicated server for deployment. The route request sends
both trip endpoints to the configured server. Official warning checks are
limited to Bulgaria and use approximate passage times at sampled points.
[Valhalla public demo usage](https://valhalla.github.io/valhalla/start/introduction/)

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

## Weather monitoring

In API mode, open **Weather monitoring** and turn on **Monitor weather**.
If you allow browser location, your current area is monitored by default.
To add a fixed area, select a point on the map or search for a place in the
location editor, set the radius, and choose **Monitor selected map location**.
You can monitor up to three areas total.

StormWatch checks each area every five minutes while the page is open.
The panel shows forecast risks and official warnings separately. You can
enable browser notifications where supported. Fixed areas are saved in this
browser.
