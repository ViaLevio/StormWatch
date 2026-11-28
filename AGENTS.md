# StormWatch repository guidance

Use the Phase 0 contracts and ADRs as the integration baseline. Coordinate
public interface changes with the backend, iOS and weather owners. Run
`scripts/verify_repo.sh` for the standard local checks.

- Backend/platform owns API, domain, persistence, infrastructure and contract generation.
- iOS owns `apps/ios`.
- Weather intelligence owns providers, ingestion, normalization, geo and intelligence after
  the Phase 0 interfaces are handed off.
- Keep external provider requests out of ordinary CI. Use synthetic weather and
  location fixtures. Keep credentials and downloaded satellite data outside Git.
- Preserve source attribution, feed freshness and the distinction between forecasts,
  observations and official warnings.
