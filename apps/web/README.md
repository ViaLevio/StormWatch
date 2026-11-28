# StormWatch Web

A browser weather map for end users. The initial view uses the shared synthetic
Sofia fixtures directly, with separate hazard and official warning layers.
Select Radar or Satellite to browse dated frames. The bundled catalog's tile
URLs are placeholders. These frames show metadata and an unavailable message.
API mode reads the live catalog route and renders compatible Web Mercator XYZ
raster tiles below the hazard overlays. Tiles must be accessible to the browser
via HTTPS or a same-origin path.

Click the map to select a point or use the browser location control. A point
outside the Sofia fixture coverage displays an empty weather panel.

```sh
npm --prefix apps/web ci
npm --prefix apps/web run dev
npm --prefix apps/web test
npm --prefix apps/web run build
```

The local development server defaults to port 5173. To connect it to the v1
backend instead of bundled fixtures, run the backend on port 8000 and start the
client with `VITE_STORMWATCH_MODE=api npm --prefix apps/web run dev`. The dev
proxy uses `STORMWATCH_API_TARGET` when set. Production API mode expects a
same-origin reverse proxy for `/api/v1`.

The interactive basemap uses MapLibre GL JS and the OpenFreeMap Positron style.
It requires WebGL and an Internet connection for basemap tiles. The weather
fixtures are bundled for local mode. MapLibre renders the basemap attribution.
[OpenFreeMap usage and attribution](https://openfreemap.org/quick_start/)
