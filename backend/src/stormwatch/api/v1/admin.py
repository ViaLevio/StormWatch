import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from stormwatch.api.errors import ApiError
from stormwatch.api.v1.installations import AUTH_RESPONSES, DbSession, private_response
from stormwatch.domain.installations import ProviderStatus, ProviderStatusResponse
from stormwatch.persistence.repositories import IngestionRunRepository

router = APIRouter(prefix="/admin", tags=["admin"])
admin_auth = HTTPBearer(scheme_name="AdminBearer", auto_error=False)


def authorize_admin(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(admin_auth)],
) -> None:
    token = cast(str | None, request.app.state.admin_token)
    if token is None:
        raise ApiError(503, "ADMIN_UNAVAILABLE", "Provider administration is unavailable")
    if credentials is None or not secrets.compare_digest(
        token.encode(), credentials.credentials.encode()
    ):
        raise ApiError(401, "ADMIN_AUTH_REQUIRED", "A valid administrator credential is required")


@router.get(
    "/providers/status",
    dependencies=[Depends(authorize_admin), Depends(private_response)],
    responses=AUTH_RESPONSES,
)
def provider_status(session: DbSession) -> ProviderStatusResponse:
    threshold = datetime.now(UTC) - timedelta(hours=1)
    results = []
    for run, last_success in IngestionRunRepository(session).status_by_product():
        results.append(
            ProviderStatus.model_validate(
                {
                    "provider": run.provider,
                    "product": run.product,
                    "status": run.status,
                    "startedAt": run.started_at,
                    "finishedAt": run.finished_at,
                    "lastSuccessAt": last_success,
                    "stale": last_success is None or last_success < threshold,
                }
            )
        )
    return ProviderStatusResponse(providers=results)
