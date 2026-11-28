# StormWatch

StormWatch is an iOS-first weather map for Bulgaria and surrounding Europe. Phase 0
established the backend, mobile and admin scaffolds, shared contracts, and provider
feasibility checks. The backend now serves the v1 weather API from synthetic fixtures.
`/health` reports liveness and `/ready` checks that the fixture services loaded.

| Directory | Contents |
| --- | --- |
| `apps/ios` | SwiftUI and XcodeGen scaffold |
| `apps/admin` | React and TypeScript scaffold |
| `backend` | FastAPI, shared models and typed provider interfaces |
| `contracts` | OpenAPI 3.1, standalone JSON Schemas and synthetic payloads |
| `infrastructure` | Local Compose with backend, PostGIS and Redis |
| `docs` | Architecture, provider evidence and workstream handoffs |

## Local development

Use Python 3.12 with uv, Node.js 22 or newer and Docker Compose v2. See the
[iOS setup](apps/ios/README.md) for Xcode and simulator requirements.

```sh
uv sync --project backend --locked
uv run --project backend uvicorn stormwatch.main:app --reload
```

The backend listens on `http://127.0.0.1:8000`. Verify repository checks and the
admin production build with `scripts/verify_repo.sh`. For the admin dev server,
use `npm --prefix apps/admin run dev` after installing dependencies.

```sh
docker compose -f infrastructure/compose.yaml up -d --build --wait
docker compose -f infrastructure/compose.yaml down
```

Compose exposes only loopback host ports. The upstream PostGIS image runs
under Docker's amd64 emulation on Apple Silicon. `POSTGRES_PASSWORD` is a local-only
development setting. Use `.env.example` as the local template. Fixture mode starts without provider credentials, a database, or Redis.

Try the fixture API with `curl 'http://127.0.0.1:8000/api/v1/weather/summary?latitude=42.6977&longitude=23.3219'`.
Queries outside the synthetic Sofia area return empty weather data.
Fixture timestamps are fixed and radius is validated but does not perform
a spatial search in fixture mode. Layer URL templates are placeholders. Set
`STORMWATCH_FIXTURE_DIR` to load another set of contract examples.

## Shared contracts

Use `uv run --project backend python scripts/validate_contracts.py` to validate
the specification, serialized schemas, and fixtures. Add `--write` to regenerate
the contract files after changing models, route definitions or examples.
`openapi.yaml` uses JSON syntax, which is valid YAML 1.2. Phase 0 defines
`latitude` and `longitude` in the query string. GeoJSON and bounds use longitude
first. See the [geospatial ADR](docs/adr/0005-geospatial-data.md).

Provider feasibility is opt-in. Run
`uv run --project backend python scripts/probe_providers.py all`.
Pass `--satellite-output .weather-data/frame.png` to save imagery locally.
Supply `METEOALARM_TOKEN` through the local environment for authorized warning
queries. See the [provider matrix](docs/providers/feasibility-matrix.md).
