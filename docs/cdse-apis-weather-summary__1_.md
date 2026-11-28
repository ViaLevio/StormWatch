# Copernicus Data Space Ecosystem (CDSE) APIs — Summary

Source: CDSE APIs documentation

The Copernicus Data Space Ecosystem provides HTTP endpoints and client libraries (notably Python) to discover, download, and process Earth observation data. Typical workflow: register at [dataspace.copernicus.eu](https://dataspace.copernicus.eu), authenticate (OIDC for downloads/openEO; OAuth for Sentinel Hub; S3 keys for object storage), then search → process or download.

## 1. Catalog APIs (discovery)

### OData

- **URL:** https://catalogue.dataspace.copernicus.eu/odata/v1/Products
- **Purpose:** Primary catalogue (same database as legacy Copernicus Hubs)
- **Features:** `$filter`, `$orderby`, `$top`, geographic `OData.CSC.Intersects`, attribute filters, `$expand=Attributes/Assets/Locations`
- **Download:** https://download.dataspace.copernicus.eu/odata/v1/Products({id})/$value with Bearer token
- **Also:** OData Subscriptions (new products), DeletedProducts endpoint
- **Documentation:** https://documentation.dataspace.copernicus.eu/APIs/OData.html

### STAC

- **URL:** https://stac.dataspace.copernicus.eu/v1/
- **Purpose:** STAC 1.1 discovery (complementary to OData)
- **Features:** `/collections`, `/search`, CQL2 filters, query/fields/sort extensions
- **Browser:** https://browser.stac.dataspace.copernicus.eu
- **Note:** Legacy https://catalogue.dataspace.copernicus.eu/stac deprecated from 17 November 2025
- **Documentation:** https://documentation.dataspace.copernicus.eu/APIs/STAC.html

## 2. Streamlined Data Access (SDA)

### openEO

- **Core endpoint:** https://openeo.dataspace.copernicus.eu/
- **Federation (partners):** https://openeofed.dataspace.copernicus.eu/
- **Purpose:** Cloud datacube processing without full local downloads
- **Clients:** Python, R, JavaScript; web editor available
- **Authentication:** OIDC required for execution (quotas/credits apply)
- **Documentation:** https://documentation.dataspace.copernicus.eu/APIs/openEO/openEO.html

## 3. Sentinel Hub APIs

Documentation hub: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub.html

| API | Purpose |
| --- | --- |
| Process API | AOI + time → images/GeoTIFF via evalscripts |
| Statistical API | Aggregates/histograms without full rasters |
| Catalog API | STAC search at https://sh.dataspace.copernicus.eu/catalog/v1/search |
| OGC (WMS/WMTS/WCS/WFS) | GIS integration via configuration instance ID |
| BYOC | Ingest your COGs from S3 into Sentinel Hub |
| Batch V2 | Large async jobs (mainly Copernicus Service accounts) |

- **Authentication:** OAuth client from Sentinel Hub dashboard; billed in Processing Units (PUs).
- **Quotas:** https://documentation.dataspace.copernicus.eu/Quotas.html

## 4. S3 access

- **Endpoint:** https://eodata.dataspace.copernicus.eu/ (alternative: https://eodata.ams.dataspace.copernicus.eu/)
- **Purpose:** High-throughput parallel reads (`s3://eodata/...`)
- **Tools:** AWS CLI, boto3, s3cmd; keys from CDSE user panel
- **Documentation:** https://documentation.dataspace.copernicus.eu/APIs/S3.html

## 5. On-Demand Production API

- **URL:** https://odp.dataspace.copernicus.eu/odata/v1
- **Purpose:** Reprocess Sentinel L0→L1/L2; Sentinel-1 backscatter/coherence; orders via OData + Data Workspace
- **Documentation:** https://documentation.dataspace.copernicus.eu/APIs/On-Demand%20Production%20API.html

## 6. Related access paths

- Direct HTTP to COGs (catalogue-linked assets)
- Data Workspace for offline (DAD) orders and some processing
- Third-party / Ecosystem services (e.g. CREODIAS) via services registry

## Weather, forecast, fog, and rain on CDSE

**Key point:** CDSE focuses on Earth observation and environmental layers, not a single operational weather API. There is no dedicated fog or rainfall forecast API in the CDSE API set.

### Data somewhat related (available on CDSE)

| Need | Data | Access | Limitations |
| --- | --- | --- | --- |
| Clouds / low clouds (fog proxy only) | Sentinel-5P L2 Cloud | OData/STAC/S3; Sentinel Hub `sentinel-5p-l2` | Observations only; no fog product |
| Cloud on optical scenes | Sentinel-2 cloud cover | STAC/OData; SH Process/Statistical | Per satellite overpass, not forecast |
| Land surface temperature | Sentinel-3 SLSTR L2 LST | SH `sentinel-3-slstr-l2` | ~1 km snapshots |
| Soil moisture / hydrology | CLMS SWI, SSM, snow, water | OData, STAC, S3, CLMS in SH | Not mm/h precipitation |
| Floods (post-event) | CEMS rapid mapping | S3 `eodata/CEMS/RM/Flood/` | Emergency mapping, not forecast |
| Atmosphere forecast (composition) | CAMS GLOBAL FC (~5 days); WMO Essential (T, MSLP, wind) | S3 only under `eodata/CAMS/` | Not rain/fog; limited archives on CDSE |
| Wet surfaces / floods | Sentinel-1 SAR | SH, OData, S3 | Indirect; not quantified rain rate |

- CAMS on CDSE: https://documentation.dataspace.copernicus.eu/Data/CopernicusServices/CAMS.html
- S5P in Sentinel Hub: https://documentation.dataspace.copernicus.eu/APIs/SentinelHub/Data/S5PL2.html

### Use other services for classic weather needs

| Need | Where |
| --- | --- |
| Hourly/global reanalysis (including total precipitation) | Climate Data Store API — ERA5 (~5-day latency for near-real-time updates) |
| Live CAMS / atmosphere forecasts | Atmosphere Data Store — not served via Sentinel Hub Process API |
| Operational rain or fog point forecasts | National NWP or commercial weather APIs |
| Satellite precipitation | NASA GPM IMERG — not a standard CDSE collection |

CDSE example for combining ERA5 (via `cdsapi`) with Sentinel Hub: https://documentation.dataspace.copernicus.eu/notebook-samples/sentinelhub/data_integration/ERA5_data_access.html

## Which API when (quick reference)

- **Find products:** OData and/or STAC
- **Bulk file download:** S3 using catalogue S3Path
- **Maps, spectral indices, small AOIs:** Sentinel Hub Process / Statistical / OGC
- **Time series and batch EO analytics:** openEO
- **Operational rain or fog forecast:** CDS/ADS/ECMWF or met APIs — not CDSE alone

## Practical recommendations

1. "Will it rain or fog at this location in the next hours/days?" — Do not rely on CDSE catalog/Process APIs alone; use CDS/ADS, ECMWF/NWS-style services, or commercial met APIs.
2. "What did clouds, LST, or soil moisture look like for my AOI?" — Use Sentinel Hub Process/Statistical or openEO on Sentinel-2/3/5P and CLMS; discover scenes via STAC/OData.
3. "Bulk atmosphere GRIB/NetCDF on CDSE object storage" — S3 under `CAMS/` (explore C3S/on the bucket as needed).
4. Research fog from space — Combine S5P cloud height/fraction with Sentinel-2; validate with stations; no official CDSE "fog" product.

---

*Generated from CDSE API documentation review. For authoritative details, use the linked documentation pages.*
