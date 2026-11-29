# EUMETSAT satellite feasibility

## Live result

EUMETView WMS 1.3.0 served layer `mtg_fd:rgb_geocolour`, GeoColour RGB for
the zero-degree Meteosat Third Generation imager (MTG FCI). The anonymous
catalog advertised ten-minute samples and a coverage box spanning approximately
81.28° W to 81.28° E and 77.35° S to 77.36° N. The Bulgaria sample used WGS84
bounds `[22, 41, 29, 45]` reprojected into EPSG:3857. The frame acquired at
08:30 UTC was retrieved at 08:59:59 UTC on 28 November 2026. The response was
a 512×432 PNG of 174,783 bytes. The measured frame age was approximately
30 minutes. This is a single measurement.

The underlying FCI full-disk instrument uses a geostationary view with
channel-dependent sampling roughly 1–2 km at nadir for normal resolution.
The WMS resamples to the requested map CRS and pixel size. The 512×432 viewport
does not indicate native sensor resolution over Bulgaria.
[MTG product distribution baseline](https://user.eumetsat.int/s3/eup-strapi-media/MTG_Products_Distribution_Baseline_MTGDIS_v4_B_8e06009946.pdf)

## Map approach

Use a timestamp-specific WMS request as the starting point for a MapLibre
raster source, with EPSG:3857 tile bounds passed to WMS and time tied to the
frame ID. The successful sample proved Web Mercator rendering and catalog
coverage. Cloud cover obscured landmarks in the latest frame. A second PNG
requested for 21 November 2026 at 10:00 UTC showed the western Black Sea
coast on the east side of the raster, consistent with the projected position
of the Varna coast near pixel `(432, 197)`. Precise alignment in MapLibre and
provider tile usage limits remain to be verified. Use Data Store and Data Tailor for scientific processing or
derived overlays if warranted.
[EUMETSAT data access](https://user.eumetsat.int/data-access?l=en)

## Access and licensing

The tested WMS route required no credential. Data Store product downloads
may require a registered EUMETSAT account, authorized product access and the
current OAuth2 v2 flow. Use EUMDAC 4 or current provider instructions with
locally injected credentials. Follow token expiry from the service and reacquire
tokens through its documented flow. Data Store authentication was not exercised.
[EUMETSAT user portal](https://user.eumetsat.int/?l=en) ·
[OAuth2 v2 guidance](https://user.eumetsat.int/news-events/events/cms.event.28)

The product page asks for EUMETSAT and NASA credit when used outside EUMETView.
Confirm this product's terms for app redistribution, caching and transformation
before deployment. EUMETSAT has different conditions for Core and Recommended
Data. The test imagery was kept outside the repository.
[GeoColour product](https://view.eumetsat.int/productviewer/productDetails/mtg_fd%3Argb_geocolour?v=default) ·
[EUMETSAT data policy](https://www-cdn.eumetsat.int/files/2026-02/44253%20-%20Basic%20Documents.pdf)

## GeoColour map and animation

The [GeoColour catalogue listing](https://user.eumetsat.int/catalogue/EO%3AEUM%3ADAT%3A0913)
identifies this visualization as free and unrestricted under CC BY 4.0 and
asks users to credit EUMETSAT and NASA. Set `STORMWATCH_LIVE_GEOCOLOUR=1`
to enable this specific product in the live imagery catalog. The web panel
shows up to seven recent observations. It plays them only while the panel
is open, and tile requests pause when the browser tab is hidden.
