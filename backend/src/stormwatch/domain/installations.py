from typing import Annotated, Literal
from uuid import UUID

from pydantic import BeforeValidator, Field, StringConstraints

from stormwatch.domain.models import ContractModel, HazardType, Latitude, Longitude, Timestamp

PushToken = Annotated[str, StringConstraints(min_length=1, max_length=512, pattern=r"^[!-~]+$")]
Radius = Annotated[float, Field(ge=1, le=100)]


class DeviceRegistration(ContractModel):
    platform: Literal["IOS", "ANDROID"]
    push_token: PushToken | None = None


class RegisteredDevice(ContractModel):
    device_id: UUID
    platform: Literal["IOS", "ANDROID"]
    installation_token: str | None = None


def require_consent(value: object) -> Literal[True]:
    if value is not True:
        raise ValueError("consent must be true")
    return True


class LocationUpdate(ContractModel):
    latitude: Latitude
    longitude: Longitude
    radius_km: Radius
    consent: Annotated[Literal[True], BeforeValidator(require_consent)]


class CurrentLocation(ContractModel):
    latitude: Latitude
    longitude: Longitude
    radius_km: Radius
    consented_at: Timestamp
    updated_at: Timestamp


class AlertPreferences(ContractModel):
    enabled: bool = False
    hazard_types: list[HazardType] = Field(
        default_factory=list, max_length=len(HazardType), json_schema_extra={"uniqueItems": True}
    )


class ProviderStatus(ContractModel):
    provider: str
    product: str
    status: Literal["RUNNING", "SUCCEEDED", "FAILED"]
    started_at: Timestamp
    finished_at: Timestamp | None
    last_success_at: Timestamp | None
    stale: bool


class ProviderStatusResponse(ContractModel):
    providers: list[ProviderStatus]
