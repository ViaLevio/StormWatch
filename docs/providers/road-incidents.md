# Road incidents and crash history: feasibility and proposal

Status: the **live incident feeds are a proposal, not approved**. Their licence and access
terms are unverified. The **Ministry crash history is implemented**; see
[mvr-crashes.md](mvr-crashes.md). Its trip fields (`crashHotspots`, `crashHistory`) are for
Agent 1 to review. The proposed `incidents` field below is not implemented.

## Sources

| Source | Content | Access | Update | Licence | Status |
| --- | --- | --- | --- | --- | --- |
| National Access Point `datasheet.api.bg`, distribution `d2-accidents` | Accidents and incidents on the national road network, DATEX II v2 | Anonymous HTTP, pull, `https://datasheet.api.bg/files/YYYYMMDD_danger_d01.xml` | 15 minutes | Catalogue states "Not declared" | **BLOCKED** until licence is confirmed |
| National Access Point `datasheet.api.bg`, distribution `d2-roadworks` | Short-term roadworks on the republican network, DATEX II v2 | Anonymous HTTP, pull, `files/YYYYMMDD_roadworks_r03.xml` | 15 minutes | "Not declared" | **BLOCKED** until licence is confirmed |
| `traffic.api.bg` (Road Infrastructure Agency, launched 29 Oct 2026) | Road conditions, roadworks, restrictions, accidents and risks on an interactive map | No documented machine-readable API found | Not documented | Not documented | **BLOCKED**: ask the agency for a feed or use only as a link |
| Ministry of Interior, "Актуални данни за ПТП" on `data.egov.bg` (dataset `4b948dd7-c9ef-4239-b2de-9b8e1c312467`) | Every accident recorded since 1 January 2024, with casualties, type, road type, municipality, time and WGS84 coordinates | `data.egov.bg` portal API (`listResources`, then CSV download) | Dataset states hourly | **CC0 1.0** (verified through the portal's terms of use) | **Implemented** for crash history; see [mvr-crashes.md](mvr-crashes.md) |

Source references:
- [accidents catalogue record](https://datex2.naps.inqms.tamtamresearch.com/naps-browser/nap/datasheet.api.bg/catalogue-record/bg-ria_d2-accidents/index.html)
- [roadworks catalogue record](https://datex2.naps.inqms.tamtamresearch.com/naps-browser/nap/datasheet.api.bg/catalogue-record/bg-ria_d2-roadworks/index.html)
- [traffic.api.bg announcement](https://www.mrrb.bg/bg/agenciya-putna-infrastruktura-puska-sistema-za-aktualna-putna-informaciya-v-realno-vreme/)
- [Ministry dataset on data.egov.bg](https://data.egov.bg/data/view/4b948dd7-c9ef-4239-b2de-9b8e1c312467)

## Probe

`scripts/probe_providers.py road-incidents` requests one accident file for today (UTC),
falling back to yesterday. It parses the XML and reports the root element and the number of
`situationRecord` elements. It does not store the file. It is opt-in and makes one request.

Result on 29 November 2026: HTTP 200, `text/xml`, 3,488 bytes, root `d2LogicalModel`,
one `situationRecord`.

Encoding finding: the file's bytes are UTF-8, but the XML declaration says `encoding="UTF-16"`.
A strict parser rejects the raw bytes. The probe falls back to decoding as UTF-8 and parses the
text, which succeeds. Any production parser needs the same handling and should log the mismatch.

## Proposed design

1. **Live feed (`providers/road_incidents/`).** Parse DATEX II situations with `defusedxml`.
   Keep the provider's identifiers and timestamps. Match records to the route corridor with the
   existing `geo/distance` helpers. Include only records active at the expected passage time.
2. **Crash history.** Implemented. See [mvr-crashes.md](mvr-crashes.md).
3. **Hotspots.** Implemented as crash concentrations in 500 m grid cells along the route. They
   are not risk rates. The `hotspots` example below is superseded by `routes[].crashHotspots`.
4. **Scheduling.** Use Agent 1's scheduler and locks, with a per-feed freshness timestamp.

## Proposed trip response fields (for Agent 1)

The `incidents` field is still a proposal. The `hotspots` field was replaced by the
implemented `routes[].crashHotspots` and `crashHistory`. Fields are additive and optional, and
each carries its own source metadata.

```json
{
  "incidents": [
    {
      "id": "nap-d01-example",
      "type": "ACCIDENT",
      "status": "ACTIVE",
      "geometry": { "type": "Point", "coordinates": [23.32, 42.69] },
      "startsAt": "2026-11-29T08:00:00Z",
      "endsAt": null,
      "source": {
        "provider": "National Access Point (RIA)",
        "product": "DATEX II accidents d01",
        "retrievedAt": "2026-11-29T09:00:00Z",
        "attribution": "Road Infrastructure Agency",
        "licenseId": null
      }
    }
  ],
  "hotspots": [
    {
      "id": "crash-hotspot-example",
      "geometry": { "type": "Point", "coordinates": [23.30, 42.70] },
      "period": { "from": "2024-11-29", "to": "2026-11-28" },
      "accidents": 12,
      "fatalities": 1,
      "injuries": 9,
      "source": {
        "provider": "Ministry of Interior",
        "product": "Актуални данни за ПТП",
        "retrievedAt": "2026-11-29T09:00:00Z",
        "attribution": "МВР, CC BY 4.0",
        "licenseId": "CC-BY-4.0"
      }
    }
  ]
}
```

The example values are illustrative. They are not measured data.

## Rules

- Historical crash records give context only. They never create an active alert.
- Active incidents show `startsAt`, `endsAt` and retrieval time, and expire when their end time passes.
- The UI labels hotspots as historical accident concentrations.
- A missing or stale feed is `unknown`, never "no incidents".

## Open questions

1. Does the National Access Point licence allow commercial redistribution and caching?
2. Does `traffic.api.bg` offer a machine-readable feed with terms?
3. How are DATEX II accident locations encoded in the live file (point coordinates or road references)? The probed file has one record; the location encoding is not yet inspected.
4. Should live incidents come from a commercial provider (HERE Traffic) instead? Its terms restrict caching and combining with open-licence data, so the licence needs review first.
