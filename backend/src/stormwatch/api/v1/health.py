from fastapi import APIRouter

from stormwatch.domain.models import Health

router = APIRouter()


@router.get("/health")
def health() -> Health:
    return Health()
