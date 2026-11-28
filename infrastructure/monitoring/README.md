# Runtime and monitoring

By default the API runs from fixtures and can start without Redis, PostgreSQL or
a telemetry collector. Configure PostgreSQL and apply migrations to enable
installation APIs, run reporting and provider freshness metrics.

## Environment

| Variable | Purpose |
| --- | --- |
| `STORMWATCH_DATABASE_URL` | PostgreSQL connection URL. Treat it as a secret. |
| `STORMWATCH_ADMIN_TOKEN` | Separate bearer credential for provider status. |
| `STORMWATCH_REDIS_URL` | Optional Redis connection URL. Use `redis://redis:6379/0` inside local Compose. |
| `STORMWATCH_CACHE_KEY` | Optional shared secret for cache key hashing. Without it, each process uses a random salt and can reuse only its own entries. |
| `STORMWATCH_CACHE_NAMESPACE` | Cache partition for a deployment or data source. The default is `fixture`. Use a distinct value for each deployment and change it to invalidate old entries. |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | Optional trusted HTTP/protobuf OTLP collector base URL. Setting it enables trace and metric export. |
| `OTEL_EXPORTER_OTLP_HEADERS` | Optional collector authorization headers, supplied through secret management. |

The development stack binds the API and PostgreSQL to loopback. Redis is internal
to Compose. Container logs rotate at 10 MB with three files per service.
Redis has a 128 MB memory cap and no persistence. Set PostgreSQL volume quotas
and backups through the deployment's storage provider. Its named development
volume has no automatic disk quota.

## Weather cache

Caching covers public weather responses only. Keys combine geographic and
one-minute time buckets with a keyed digest of the exact coordinates and query
filters. Nearby points and different forecast windows remain separate. Use
a shared secret and namespace across replicas that serve the same product
configuration. Do not share a namespace and key across fixture and live modes.

| Product | Maximum Redis TTL | Maximum source age for a cache hit |
| --- | --- | --- |
| Current conditions | 30 s | 10 min |
| Forecast | 120 s | 30 min |
| Hazards and hazard details | 30 s | 5 min |
| Warnings | 15 s | 2 min |
| Layers | 30 s | 5 min |
| Summary | 30 s | Earliest component deadline |

The cache checks freshness on lookup and honors earlier expiry or validity
boundaries. Empty, partial, stale, or corrupted entries are bypassed. Redis
errors fall back to the underlying service with short connection and read
timeouts. The service's own freshness flags remain authoritative when it
returns directly. Keep private data and bearer credentials out of provider
payloads, including layer URLs.

## Scheduled ingestion

Register real tasks in the weather intelligence workstream and call the runner
from a scheduler. The callable is synchronous and receives a run ID and the
scheduled UTC timestamp.

```python
from stormwatch.persistence.database import make_engine
from stormwatch.runtime.ingestion import (
    Feed, IngestionRunner, PostgresIngestionLock, PostgresRunReporter,
)

engine = make_engine()
runner = IngestionRunner(PostgresIngestionLock(engine), PostgresRunReporter(engine))
# In the scheduler callback:
# result = runner.run_once(Feed(provider, product), scheduled_at, adapter_task)
```

One session-level Postgres advisory lock is held per provider/product until the
callable returns. The lock uses a dedicated unpooled connection, leaving the
application pool available for run reporting. A competing invocation returns `BUSY` without a run record.
Start and completion are committed independently. A failed task records a generic
error code. Job implementations should enforce timeouts and make writes idempotent.
If a worker is killed, Postgres releases its session lock when the connection ends.
A previously recorded run can remain `RUNNING` after a crash. The runtime
supplies coordination and reporting. External scheduling and provider jobs are
separate work.

## Telemetry and rollout

Request logs contain method, route template, status, latency and request ID.
Traces and the `http.server.request.duration` histogram carry normalized
route and method attributes. Request URLs, query strings, bodies, credentials
and exception messages are excluded from these signals. Provider freshness
is exported as `stormwatch.provider.last_success.age` in seconds per
provider/product. Products without a successful run have no age sample.

Use TLS and deployment-managed secrets outside loopback development. Keep
reverse-proxy access logs disabled or redacted for sensitive endpoints.
GitHub CI uses read-only repository contents access and local fixture,
PostGIS and Redis checks. It requires no weather-provider or staging credentials.

To roll back A4, redeploy the previous image. A4 has no database migration.
Redis is optional and can be disabled by unsetting its URL. Disabling OTLP
export requires removing the endpoint setting. Old cache keys expire on their
original TTLs.
