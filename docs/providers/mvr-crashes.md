# Ministry of the Interior road-crash history

Status: **implemented, not scheduled**. The ingestion job and the trip enrichment exist. No
scheduler runs the job yet, so history appears only after someone runs it (see
[Operation](#operation)).

The trip response gains additive optional fields, `routes[].crashHotspots` and
`crashHistory`. The trip response is a shared contract, so Agent 1 must review that change.

## Source

| Item | Value |
| --- | --- |
| Publisher | Ministry of the Interior of Bulgaria |
| Portal | `data.egov.bg`, dataset `4b948dd7-c9ef-4239-b2de-9b8e1c312467` |
| Content | Every road crash recorded since 1 January 2024 |
| Licence | **CC0 1.0.** The dataset's `terms_of_use_id` is 1, which the portal's `getTermsOfUseDetails` resolves to CC0. registri.bg describes the data as CC BY, which is wrong for this dataset. |
| Update | Rebuilt by the portal; the dataset states hourly |
| Format | CSV, UTF-8 with a byte order mark, about 24 MB |

Because the licence is CC0, caching, redistribution and combining the data with other sources
are allowed. The job still records the attribution and the licence in the response so that
the provenance is visible.

### Access

The portal API is POST-only. The job does the following:

1. `POST /api/listResources` with `{"criteria": {"dataset_uri": ...}}` to find the CSV.
2. `GET /resource/download/{uri}/csv`.

The portal builds the CSV on demand, and a download takes 60 to 90 seconds. The job allows
300 seconds and refuses a body larger than 64 MB. The resource URI changes whenever the portal
rebuilds the file, so the job discovers the URI each run and picks the newest CSV of the
dataset. It never stores the resource URI.

The `testdata.egov.bg` identifiers that appear in the portal's public examples are invalid on
production.

## What the CSV contains

Columns: `diedcount`, `injuredcount`, `participantcount`, `crashtype`, `ptp_place`,
`ptp_placecharacteristics`, `ptp_roadclass`, `year`, `region`, `hourofday`, `dayofweek`,
`month`, `latitude`, `longitude`, `municipality`, `location`, `day`, `ismajor`,
`crashdatetime`.

- Coordinates are decimal degrees (WGS84 range) although the portal description mentions
  BGS2005. No reprojection is needed, so there is no `pyproj` dependency.
- `crashdatetime` has no time zone. It is local time in Bulgaria and is converted to UTC with
  `Europe/Sofia`.
- There is no stable crash identifier. The job derives one from a hash of the row's key
  fields, so re-running the job is idempotent and exact duplicate rows collapse into one.

Measured on 29 November 2026 (103,127 rows):

| Outcome | Rows |
| --- | ---: |
| Stored | 99,007 |
| No coordinates (3.9%) | 4,063 |
| Outside the Bulgaria bounds | 36 |
| Exact duplicates | 21 |
| Invalid or in the future | 0 |

The parser skips and counts these rows. It never repairs a row or guesses a position. Crashes
without coordinates cannot be placed on a route, so a route's counts are a lower bound.

The parser rejects the whole file when the columns change, the file is not UTF-8, it has more
than 500,000 rows, or it yields no usable records.

## Storage

Table `road_crashes` (migration `0002`), with a PostGIS `geography(Point, 4326)` column and
indexes on position, time and ingestion run.

Each run is a snapshot. It upserts every row and then deletes the rows that belong to other
runs, so a crash the Ministry removes also disappears here. A guard keeps the previous
snapshot when the new one has less than half the stored rows (once at least 1,000 are stored),
so a truncated download cannot erase the history.

## How hotspots are found

1. The route line is searched for crashes within **250 m** that happened in the last
   **730 days**. The search splits the line into overlapping chunks of 32 vertices. A single
   `ST_DWithin` on a long route has a huge bounding box and is slow. Chunking is about 13 times
   faster on a 506 km route and returns identical rows.
2. The crashes are grouped in a fixed grid of **500 m** cells.
3. A cell with at least **5** crashes is a hotspot. At most **20** are returned, worst first by
   fatalities, then injuries, then number of crashes.

Real routes, for orientation: Sofia to Plovdiv (149 km) returns 20 hotspots in about 1.7 s
including the routing call.

### Limits

- A cluster that falls across a cell edge splits into two smaller cells and may fall below the
  threshold. The grid is deterministic and simple on purpose.
- The numbers are concentrations. Without traffic volumes they are not risk rates, and a busy
  junction scores high because it is busy. The UI must say "historical crash concentrations".
- History never creates an alert. It is context only.
- `crashHotspots` is `null` when the history is unknown (no database, no data, or data older
  than 72 hours). It is an empty list when the history is known and no hotspot was found.
  Unknown never means safe.

## Operation

Apply the migration, then run the job:

```sh
uv run --project backend alembic -c backend/alembic.ini upgrade head
STORMWATCH_DATABASE_URL=... uv run --project backend python -m stormwatch.ingestion.crash_history
```

In Compose:

```sh
docker compose -f infrastructure/compose.yaml run --rm --no-deps backend \
  python -m stormwatch.ingestion.crash_history
```

The job takes the Postgres advisory lock, so two overlapping runs cannot both write. A run
that finds the lock held exits with 0 and does nothing. A failed run exits with 1 and keeps
the previous snapshot. The job logs counts only.

The job reports through the ingestion run table, so the feed appears in the provider status
as `bg-mvr / road-crashes`.

Known gap: the admin status marks any product stale after one hour. A daily job therefore
shows as stale there, even when it is healthy. The trip enrichment uses its own 72-hour
freshness rule. Scheduling the job and a per-feed staleness threshold belong to Agent 1.

A daily run is enough. The portal says the data refreshes hourly, but the file is large and
the two-year history changes slowly.

## Verification

- Parser, adapter and hotspot unit tests, including a fixture of ten real rows with each kind
  of bad row.
- PostGIS integration tests for the snapshot, the corridor search (distance, time window,
  chunk boundaries), the truncation guard, idempotent runs and trip enrichment.
- Contract tests for the trip response with and without history.
- A mutation check: ten deliberate defects (for example no chunk overlap, no pruning, stale
  data served, time zone ignored) were each caught by at least one test.
