# PostGIS integration tests

Use an empty disposable database with a name ending in `_test`. The tests
apply and downgrade migrations and roll back fixture writes. The normal suite
skips this directory's database tests when the test URL is absent.

```sh
docker compose -f infrastructure/compose.yaml up -d --wait postgres
docker compose -f infrastructure/compose.yaml exec -T postgres \
  createdb -U stormwatch stormwatch_persistence_test
export STORMWATCH_TEST_DATABASE_URL='postgresql+psycopg://stormwatch:stormwatch-local@127.0.0.1:5432/stormwatch_persistence_test'
uv run --project backend pytest backend/tests
```

To include Redis cache integration tests, start the test override and export
the loopback Redis URL before running pytest:

```sh
docker compose -f infrastructure/compose.yaml -f infrastructure/compose.test.yaml up -d --wait redis
export STORMWATCH_TEST_REDIS_URL='redis://127.0.0.1:16379/0'
```

Live provider feasibility checks are separate and opt-in through
`scripts/probe_providers.py`.
