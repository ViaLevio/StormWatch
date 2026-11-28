# ADR 0006 · Anonymous installation authorization

## Status

Implemented for the A3 backend. Shared API additions are available for workstream review.

## Context

StormWatch needs authenticated device registration updates, alert preferences,
and consented monitoring without requiring a user account. A device's public
identifier can appear in client state and must never identify the authenticated
installation by itself.

## Decision

A registration without authorization creates an installation and returns a
server-generated opaque bearer token with 256 bits of randomness. The server
stores its SHA-256 digest and never returns the secret again. Store the secret
in the platform credential store. Use HTTPS outside loopback development.

Authenticated calls derive their device ID from the token at request time.
The request never selects another device by ID. Registration with a bearer token
updates only that installation's push token. Explicit null clears the push
token. Location writes require explicit consent. Deleting the current location
withdraws that monitoring consent and deletes its stored position. A later
update requires consent again.

Provider status uses a separate deployment-managed bearer credential. Keep it
server-side and rotate it through the deployment environment. Installation
credentials grant no administration access. Responses containing installation
or administration data set `Cache-Control: no-store`.

## Alternatives

An account-based identity system would support recovery and cross-device
settings but would require additional identity infrastructure. A token derived
from a client-supplied device ID would not establish installation ownership.

## Consequences

Loss of the installation secret requires a new registration. Device recovery,
token rotation, enrollment rate limiting and administration role management
need additional runtime work. Keep credentials, APNs tokens and monitoring
coordinates out of application and reverse-proxy request logs.
