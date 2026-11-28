# APEx Algorithm Catalogue — Weather & Climate-Related Services

Source: APEx Algorithm Catalogue

The APEx (ESA Platform for Exploitation) Algorithm Catalogue is a registry of runnable Earth observation algorithms (openEO User Defined Processes and EO Application Packages on APEx-compatible clouds, often including Copernicus Data Space openEO).

This document summarizes catalogue entries relevant to weather, climate change monitoring, hydrology, and related hazards — based on catalogue pages and the ESA-APEx/apex_algorithms metadata repository.

## Important limitation

The catalogue is not a numerical weather prediction (NWP) service. There is no dedicated algorithm in the reviewed entries that provides:

- Operational rainfall amount forecasts
- Fog or visibility forecasts
- Point weather forecasts comparable to national met services

ERA5 appears only as auxiliary input (e.g. WorldCereal crop mapping), not as a standalone weather extraction service.

For forecasts and reanalysis grids, use Copernicus CDS/ADS, ECMWF, or national met APIs. Use APEx for satellite-based monitoring and change detection tied to weather impacts.

## How to discover and run services

1. Browse [algorithm-catalogue.apex.esa.int](https://algorithm-catalogue.apex.esa.int) and filter by tags such as Climate, Change Detection, Natural Hazards.
2. Open an app page for Execution information, platform links, and examples.
3. Typical pattern on CDSE openEO:

```python
import openeo

connection = openeo.connect("https://openeo.dataspace.copernicus.eu").authenticate_oidc()
cube = connection.datacube_from_process(
    "<process_id>",
    namespace="https://raw.githubusercontent.com/ESA-APEx/apex_algorithms/...",
    **{... parameters ...}
)
job = cube.create_job(title="...")
job.start_and_wait()
job.get_results().download_files()
```

## Services by theme

### Temperature and urban heat

| Service | Catalogue URL | Purpose |
| --- | --- | --- |
| Land Surface Temperature (Sentinel-3) | https://algorithm-catalogue.apex.esa.int/apps/land_surface_temperature | LST in °C from Sentinel-3 SLSTR + OLCI (Climate tag). |
| Urban Heat Island Intensity (JJA) | https://algorithm-catalogue.apex.esa.int/apps/UHI_per_pixel | Summer mean Landsat 8/9 TIRS LST vs local rural reference — seasonal / multi-year heat patterns. |

### Floods and heavy-rain impacts (not rainfall rasters)

| Service | Catalogue URL | Purpose |
| --- | --- | --- |
| GFM Temporal Aggregation | https://algorithm-catalogue.apex.esa.int/apps/gfm_temporal_aggregation | Temporal stats on Copernicus Global Flood Monitoring layers (extent, frequency, likelihood). |
| Flood Detection (S1/S2 Fusion) | https://algorithm-catalogue.apex.esa.int/apps/flood_detection | Flood/water extent from Sentinel-1 VV + Sentinel-2 under cloud. |

### Snow and cold-season conditions

| Service | Catalogue URL | Purpose |
| --- | --- | --- |
| Snow Classifier | https://algorithm-catalogue.apex.esa.int/apps/snow_classifier | Snow mask from Sentinel-2 L2A (NDSI + NDVI). |
| NDSI | https://algorithm-catalogue.apex.esa.int/apps/ndsi | Snow index from Sentinel-2. |

### Cloud detection (observations, not fog forecast)

| Service | Catalogue URL | Purpose |
| --- | --- | --- |
| Braaten-Cohen-Yang Cloud Detection | https://algorithm-catalogue.apex.esa.int/apps/cohen_braaten_yang_cloud_detection | Thick/thin cloud on Sentinel-2 L2A. |
| Hollstein Cloud Detection | https://algorithm-catalogue.apex.esa.int/apps/hollstein_cloud_detection | Alternative S2 cloud mask. |
| Cloudless Mosaic | https://algorithm-catalogue.apex.esa.int/apps/cloudless_mosaic | Cloud-minimized composites for downstream analysis. |

### Drought and vegetation stress (weather effects)

| Service | Catalogue URL | Purpose |
| --- | --- | --- |
| NDVI Anomaly Detection | https://algorithm-catalogue.apex.esa.int/apps/ndvi_anomaly_detection | Month vs climatological NDVI; vegetation loss (e.g. drought). |
| Variability Map | https://algorithm-catalogue.apex.esa.int/apps/variabilitymap | Field fAPAR variability; docs cite drought, storms, floods. |
| Biophysical parameters (biopar) | https://algorithm-catalogue.apex.esa.int/apps/biopar | LAI, fAPAR, etc. with strict cloud masking. |

### Hydrology, moisture, soils

| Service | Catalogue URL | Purpose |
| --- | --- | --- |
| Sentinel-1 SAR Coherence | https://algorithm-catalogue.apex.esa.int/apps/sentinel1_sar_coherence | Coherence time series; sensitivity to snow, moisture, vegetation. |
| Bare surface composite (SCMaP) | https://algorithm-catalogue.apex.esa.int/apps/scmap | Continental bare-soil composites; moisture affects reflectance. |
| Peak/valley time series | https://algorithm-catalogue.apex.esa.int/apps/peakvalley | Peaks/valleys in generic time series; hydrology and climate analysis. |

### Fire and atmosphere-related

| Service | Catalogue URL | Purpose |
| --- | --- | --- |
| Wildfire visualization | https://algorithm-catalogue.apex.esa.int/apps/wildfire_visualization | Fire-related visualization. |
| Fire boundary | https://algorithm-catalogue.apex.esa.int/apps/fire_boundary | Fire boundary mapping. |
| S2/S1 forest fire progression | https://algorithm-catalogue.apex.esa.int/apps/s2_s1_forest_fire_progression | Fire progression from S1/S2. |
| ARVI | https://algorithm-catalogue.apex.esa.int/apps/atmospheric_resistant_vegetation_index | Vegetation index with haze/smoke/aer correction. |

### ERA5 as auxiliary data only

| Service | Catalogue URL | Note |
| --- | --- | --- |
| WorldCereal crop extent | https://algorithm-catalogue.apex.esa.int/apps/worldcereal_crop_extent | Lists ECMWF ERA5 among inputs for crop extent — not a weather product service. |

## Goal → suggested catalogue entry

| Your goal | Start with |
| --- | --- |
| Flood extent / frequency after wet periods | gfm_temporal_aggregation, flood_detection |
| Heat and urban warming | UHI_per_pixel, land_surface_temperature |
| Snow cover change | snow_classifier, ndsi |
| Drought-like vegetation change | ndvi_anomaly_detection, variabilitymap |
| Surface moisture / wetness (SAR) | sentinel1_sar_coherence |
| Hourly rain, fog, or point forecast | Not in APEx catalogue — use CDS/ECMWF/met APIs |

## Relation to Copernicus Data Space (CDSE)

Many APEx services execute on openEO backends including CDSE. That complements but does not replace CDSE catalogue APIs (OData, STAC, Sentinel Hub, S3). APEx adds pre-packaged processing workflows registered in a central catalogue.

For a broader CDSE API and weather-data overview, see the companion document `cdse-apis-weather-summary.pdf` in this repository folder.

---

*Generated from APEx Algorithm Catalogue review. For authoritative details, use each app's page on algorithm-catalogue.apex.esa.int.*
