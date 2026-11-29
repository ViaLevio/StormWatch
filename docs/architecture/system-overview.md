# System overview

Explore the seven [architecture diagrams and implementation notes](current-architecture.md) or [download the illustrated overview (PDF)](StormWatch-architecture.pdf).

StormWatch uses a modular FastAPI backend and native SwiftUI iOS client.
A React admin application will display protected operational status.
Android can later share the HTTP and geospatial contracts.

Weather adapters acquire satellite and radar observations, model forecasts and
official warnings. Ingestion normalizes inputs before persistence in PostGIS
or optional caching in Redis. The API serves normalized data with provenance
and freshness. Phase 0 proves the development scaffold and interfaces.
