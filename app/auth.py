"""X-Service-Token check for every route except /health."""

import hmac

from fastapi import Depends, Header

from app.config import Settings, get_settings
from app.problems import ProblemError


def require_service_token(
    x_service_token: str | None = Header(default=None),
    settings: Settings = Depends(get_settings),  # noqa: B008 - FastAPI dependency
) -> None:
    expected = settings.scoring_service_token
    if (
        not expected
        or x_service_token is None
        or not hmac.compare_digest(x_service_token.encode(), expected.encode())
    ):
        raise ProblemError(401, "Unauthorized", "Missing or invalid X-Service-Token")
