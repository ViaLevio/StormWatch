# Components

```mermaid
flowchart LR
    iOS --> API
    Admin --> API
    API --> Services
    Services --> PostGIS
    Services --> Redis
    Jobs --> ProviderProtocols[Provider protocols]
    Adapters --> ProviderProtocols
    Adapters --> Remote[Weather data sources]
    Jobs --> PostGIS
```
