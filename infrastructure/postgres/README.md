# StormWatch PostGIS

A2 stores device registrations, one consented monitored location per installation,
alert preferences, normalized hazards and official warnings, observation and forecast
references, layer frames, ingestion runs and queued notification delivery records.
Repositories use the caller's SQLAlchemy session and transaction. Fixture weather
routes continue to run independently of the database.

Apply `alembic -c backend/alembic.ini upgrade head` from the repository root
through the backend uv environment. Set `STORMWATCH_DATABASE_URL` to a
`postgresql+psycopg` URL for the target database. PostGIS must be available on the
server. The migration installs the extension if missing, so the migration role
needs that privilege or a database administrator must install it first. Upgrades
should use a migration role separate from the eventual application role.

Hazard coverage and radius are evaluated against PostGIS geography, using meters
internally. Map bounds use an indexed WGS84 geometry cast and split requests
that cross the antimeridian into two envelopes. Provider shapes that cross
the antimeridian must be cut into GeoJSON parts before persistence. Queries
limit the number of returned records and order them by latest validity start,
then public ID. Provider records are deduplicated by provider, product and
provider item ID. Earlier retrievals cannot replace newer payloads.

## Retention

- Replace the current location in place on updates and retain no location history.
  Delete the row on consent withdrawal and delete device-scoped data on device
  deletion. The monitoring service should expire a current location after 30 days
  without an update.
- Retain normalized weather metadata for 30 days after its later usable or
  retrieval time. Preserve active official warnings while in effect. Provider
  storage terms may require shorter retention. Raw provider responses and
  downloaded imagery stay outside this schema.
- Keep ingestion run metadata and notification delivery records for 30 days,
  subject to device deletion and applicable provider agreements. Never log or
  persist request headers in these records.

The schema provides timestamp indexes and deletion operations. Scheduled
expiry and consent withdrawal through the API are later work.

## Rollback

Revision `0001` is reversible as schema DDL. Downgrading to base drops the
nine application tables and their data and leaves the PostGIS extension in
place. Back up data before downgrading any database containing application
records.
