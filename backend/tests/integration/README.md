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

Live provider feasibility checks are separate and opt-in through
`scripts/probe_providers.py`.
