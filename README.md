# StormWatch

StormWatch is an iOS-first weather map for Bulgaria and surrounding Europe. Phase 0
established the backend, mobile and admin scaffolds, shared contracts, and provider
feasibility checks. The backend now serves the v1 weather API from synthetic fixtures.
`/health` reports liveness and `/ready` checks that the fixture services loaded.

| Directory | Contents |
| --- | --- |
| `apps/ios` | SwiftUI and XcodeGen scaffold |
| `apps/admin` | React and TypeScript scaffold |
| `apps/web` | Browser weather map and fixture dashboard |
| `backend` | FastAPI, shared models and typed provider interfaces |
| `contracts` | OpenAPI 3.1, standalone JSON Schemas and synthetic payloads |
| `infrastructure` | Local Compose with backend, PostGIS and Redis |
| `docs` | Architecture, provider evidence and workstream handoffs |

## Local development

Use Python 3.12 with uv, Node.js 22 or newer and Docker Compose v2. See the
[iOS setup](apps/ios/README.md) for Xcode and simulator requirements.

```sh
uv sync --project backend --locked
uv run --project backend uvicorn stormwatch.main:app --reload --no-access-log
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

For the end-user browser app, see the [web client setup](apps/web/README.md).

## Persistence

The weather API still runs from fixtures without a database. Installation and
provider-status routes require PostGIS. To provision it for a host-run backend, run:

```sh
docker compose -f infrastructure/compose.yaml up -d --wait postgres
export STORMWATCH_DATABASE_URL='postgresql+psycopg://stormwatch:stormwatch-local@127.0.0.1:5432/stormwatch'
uv run --project backend alembic -c backend/alembic.ini upgrade head
```

See [database integration tests](backend/tests/integration/README.md) and the
[persistence notes](infrastructure/postgres/README.md) for spatial behavior,
retention, and rollback.

## Installation and provider status API

Start the backend with `STORMWATCH_DATABASE_URL` set after applying migrations.
For a Compose-run backend, use the Compose hostname `postgres` instead of
`127.0.0.1` in that URL and run the migration in a one-off backend container:

```sh
docker compose -f infrastructure/compose.yaml up -d --wait postgres
export STORMWATCH_DATABASE_URL='postgresql+psycopg://stormwatch:stormwatch-local@postgres:5432/stormwatch'
docker compose -f infrastructure/compose.yaml build backend
docker compose -f infrastructure/compose.yaml run --rm --no-deps backend alembic upgrade head
docker compose -f infrastructure/compose.yaml up -d --wait backend
```

- `POST /api/v1/devices` accepts the platform and an optional push token. A new
  installation receives a bearer credential once. Repeat the call with the
  bearer credential to update that installation's push token.
- `GET`, `PUT` and `DELETE /api/v1/locations/current` operate on the calling
  installation. `PUT` requires `consent: true`. `DELETE` withdraws monitoring
  consent and removes the stored location.
- `GET` and `PUT /api/v1/preferences` read or replace the calling
  installation's alert preferences.
- `GET /api/v1/admin/providers/status` requires `STORMWATCH_ADMIN_TOKEN` as
  a separate bearer credential. Status comes from persisted ingestion runs.
  A product is stale if its latest successful run is missing or is over an
  hour old. An empty installation has no provider runs to report.

The [installation ADR](docs/adr/0006-installation-authorization.md) describes
credential handling. Configure HTTPS before serving credentials outside
loopback. Disable or redact access logs at any reverse proxy.

The fixture hazard list accepts `limit` (1–100, default 50) and `offset`, and
returns `nextOffset` when another page is available. Its point and radius
parameters follow the v1 contract. In fixture mode they use the synthetic
Sofia coverage described above. The PostGIS spatial repositories are available
for the later provider-backed weather integration.

## Runtime options

Redis caching and OpenTelemetry export are optional. See the
[runtime and monitoring guide](infrastructure/monitoring/README.md) for
environment variables, ingestion scheduling interfaces, cache behavior and
deployment settings.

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
