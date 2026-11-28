from fastapi import Request
from fastapi.responses import JSONResponse

from stormwatch.domain.models import ErrorResponse


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status = status
        self.code = code
        self.message = message


def error_response(request: Request, error: ApiError) -> JSONResponse:
    body = ErrorResponse(
        code=error.code, message=error.message, request_id=request.state.request_id
    )
    headers = {"X-Request-ID": body.request_id, "Cache-Control": "no-store"}
    if error.status == 401:
        headers["WWW-Authenticate"] = "Bearer"
    return JSONResponse(
        body.model_dump(mode="json", by_alias=True, exclude_none=True),
        status_code=error.status,
        headers=headers,
    )
