import hashlib
import re
import secrets
from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from stormwatch.api.errors import ApiError
from stormwatch.domain import installations as domain
from stormwatch.domain.models import ErrorResponse, HazardType
from stormwatch.persistence.models import Device
from stormwatch.persistence.repositories import (
    AlertPreferenceRepository,
    DeviceRepository,
    LocationRepository,
)


def private_response(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


router = APIRouter(tags=["installations"], dependencies=[Depends(private_response)])
installation_auth = HTTPBearer(scheme_name="InstallationBearer", auto_error=False)
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(installation_auth)]
TOKEN_FORMAT = re.compile(r"sw_install_[A-Za-z0-9_-]{43}")
AUTH_RESPONSES: dict[int | str, dict[str, Any]] = {
    401: {
        "model": ErrorResponse,
        "headers": {
            "WWW-Authenticate": {
                "schema": {"type": "string"},
            }
        },
    }
}


def session_for_request(request: Request) -> Iterator[Session]:
    engine = cast(Engine | None, request.app.state.database)
    if engine is None:
        raise ApiError(503, "DATABASE_UNAVAILABLE", "Persistence is unavailable")
    with Session(engine) as session, session.begin():
        yield session


DbSession = Annotated[Session, Depends(session_for_request, scope="function")]


def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("ascii")).hexdigest()


def authenticate_device(
    credentials: HTTPAuthorizationCredentials | None, session: Session
) -> Device:
    if credentials is not None and TOKEN_FORMAT.fullmatch(credentials.credentials):
        device = DeviceRepository(session).by_installation_key(token_hash(credentials.credentials))
        if device is not None:
            return device
    raise ApiError(401, "INSTALLATION_AUTH_REQUIRED", "A valid installation credential is required")


def require_device(credentials: Credentials, session: DbSession) -> Device:
    return authenticate_device(credentials, session)


Installation = Annotated[Device, Depends(require_device)]


@router.post(
    "/devices",
    responses={
        201: {"model": domain.RegisteredDevice},
        409: {"model": ErrorResponse},
        **AUTH_RESPONSES,
    },
)
def register_device(
    body: domain.DeviceRegistration,
    request: Request,
    session: DbSession,
    credentials: Credentials,
    response: Response,
) -> domain.RegisteredDevice:
    devices = DeviceRepository(session)
    if "authorization" in request.headers:
        device = authenticate_device(credentials, session)
        if device.platform != body.platform:
            raise ApiError(409, "PLATFORM_MISMATCH", "The installation platform cannot be changed")
        if "push_token" in body.model_fields_set:
            devices.set_push_token(device.id, body.push_token)
        return domain.RegisteredDevice(device_id=device.id, platform=body.platform)
    token = f"sw_install_{secrets.token_urlsafe(32)}"
    device = devices.register(body.platform, token_hash(token))
    if body.push_token is not None:
        devices.set_push_token(device.id, body.push_token)
    response.status_code = 201
    return domain.RegisteredDevice(
        device_id=device.id, platform=body.platform, installation_token=token
    )


@router.get("/locations/current", responses={**AUTH_RESPONSES, 404: {"model": ErrorResponse}})
def current_location(device: Installation, session: DbSession) -> domain.CurrentLocation:
    location = LocationRepository(session).get(device.id)
    if location is None:
        raise ApiError(404, "LOCATION_NOT_FOUND", "No monitored location is available")
    return domain.CurrentLocation(
        longitude=location.position[0],
        latitude=location.position[1],
        radius_km=location.radius_km,
        consented_at=location.consented_at,
        updated_at=location.updated_at,
    )


@router.put("/locations/current", responses=AUTH_RESPONSES)
def update_location(
    body: domain.LocationUpdate, device: Installation, session: DbSession
) -> domain.CurrentLocation:
    store = LocationRepository(session)
    store.put(device.id, (body.longitude, body.latitude), body.radius_km, datetime.now(UTC))
    return current_location(device, session)


@router.delete("/locations/current", status_code=204, responses=AUTH_RESPONSES)
def delete_location(device: Installation, session: DbSession) -> None:
    LocationRepository(session).delete(device.id)


@router.get("/preferences", responses=AUTH_RESPONSES)
def get_preferences(device: Installation, session: DbSession) -> domain.AlertPreferences:
    preference = AlertPreferenceRepository(session).get(device.id)
    if preference is None:
        return domain.AlertPreferences()
    return domain.AlertPreferences(
        enabled=preference.enabled,
        hazard_types=[HazardType(item) for item in preference.hazard_types],
    )


@router.put("/preferences", responses=AUTH_RESPONSES)
def put_preferences(
    body: domain.AlertPreferences, device: Installation, session: DbSession
) -> domain.AlertPreferences:
    if len(set(body.hazard_types)) != len(body.hazard_types):
        raise ApiError(422, "VALIDATION_ERROR", "hazardTypes must contain unique values")
    AlertPreferenceRepository(session).put(device.id, body.enabled, body.hazard_types)
    return body
