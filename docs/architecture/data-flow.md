# Weather data flow

```mermaid
flowchart LR
    Satellite --> Observation
    Radar --> Observation
    Models --> Forecast
    Authorities --> Warning
    Observation --> Normalize
    Forecast --> Normalize
    Warning --> Normalize
    Normalize --> Storage[PostGIS and Redis]
    Storage --> API
    API --> iOS
```

Use separate acquisition, issuance, validity and retrieval times. Preserve the
authority severity and identifier independently of StormWatch risk severity.
